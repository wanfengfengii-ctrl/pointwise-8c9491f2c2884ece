import json

from tests import DeskCase, record


class IntakeTests(DeskCase):
    def test_v1_claim_create_listen_and_review_inbox(self):
        claim = self.claim()
        self.assertEqual(self.claim(), claim)
        self.assertEqual(self.inbox(), [{'kind': 'transcribe', 'claim_id': claim['claim_id'], 'recording_id': 'river'}])
        draft = self.create()
        self.assertEqual(draft, {'draft_id': 1, 'revision': 1})
        listen = self.get('/listen', recording_id='river', window='开场')
        self.assertEqual(listen, {'recording_id': 'river', 'source': 'oral-archive:river-interview-A',
                                  'start_ms': 0, 'end_ms': 1200, 'window': '开场'})
        self.assertEqual(self.read()['segments'][0]['source'], listen)
        [task] = self.inbox()
        self.assertEqual((task['kind'], task['claim_id'], task['draft_id'], task['revision']),
                         ('review_draft', claim['claim_id'], draft['draft_id'], 1))
        self.assertEqual(task['segments'][0], {'segment_id': 'S1', 'source': listen})
        self.claim(shift_id='missing', expected=404)
        self.claim(recording_id='missing', expected=404)
        self.get('/shift', 404, shift_id='missing')

    def test_v1_invalid_source_preserves_intake(self):
        self.claim()
        before = self.inbox()
        for selector in ({'window': '不存在'}, {'start_ms': 0, 'end_ms': 3001},
                         {'recording_id': 'other', 'window': '开场'}):
            with self.subTest(selector=selector):
                error = self.post('/drafts', 400, recording_id='river', segments=[
                    {'segment_id': 'S1', 'source': {'window': '开场'}, 'words': ['桥']},
                    {'segment_id': 'S2', 'source': selector, 'words': ['灯']},
                ])
                self.assertEqual(error['error']['code'], 'invalid_request')
                self.assertEqual(self.inbox(), before)
        self.get('/draft', 404, draft_id=1)
        self.post('/drafts', 404, recording_id='missing', segments=[
            {'segment_id': 'S1', 'source': {'window': '开场'}, 'words': ['桥']},
        ])
        self.assertEqual(self.create()['draft_id'], 1)

    def test_v1_seed_retry_preserves_records_and_adds_missing_keys(self):
        claim = self.claim()
        self.create()
        self.save(1, record('S1', 1, '旧字'))
        note = self.note(0, 1, required=False)
        original_draft = self.read()
        original_audio = self.get('/listen', recording_id='river', window='开场')
        day = self.get('/shift', shift_id='day')['shift']
        catalog = [
            {'recording_id': 'river', 'duration_ms': 100, 'source': 'oral-archive:changed',
             'windows': {'开场': {'start_ms': 0, 'end_ms': 100}}},
            {'recording_id': 'porch', 'duration_ms': 200, 'source': 'oral-archive:porch',
             'windows': {'开场': {'start_ms': 10, 'end_ms': 200}}},
        ]
        (self.workspace / 'recordings.json').write_text(json.dumps(catalog), encoding='utf-8')
        seed_path = self.workspace / 'seed.json'
        seed_path.write_text(json.dumps({'recording_manifest': 'recordings.json', 'shifts': [
            {'shift_id': 'day', 'label': '已改名称'}, {'shift_id': 'late', 'label': '夜班'},
        ]}), encoding='utf-8')
        self.restart(seed_path)
        self.assertEqual(self.read(), original_draft)
        self.assertEqual(self.get('/note', note_id=note['note_id']), note)
        self.assertEqual(self.claim(), claim)
        self.assertEqual(self.get('/listen', recording_id='river', window='开场'), original_audio)
        self.assertEqual(self.get('/shift', shift_id='day')['shift'], day)
        self.assertEqual(self.get('/shift', shift_id='evening')['shift']['label'], '晚班')
        self.assertEqual(self.get('/shift', shift_id='late')['shift']['label'], '夜班')
        self.assertEqual(self.get('/listen', recording_id='porch', window='开场'), {
            'recording_id': 'porch', 'source': 'oral-archive:porch', 'start_ms': 10, 'end_ms': 200, 'window': '开场',
        })
        self.restart(seed_path)
        self.assertEqual(self.read(), original_draft)

    def test_v2_invalid_windows_preserve_existing_listen_ranges(self):
        initial = self.get('/listen', recording_id='river', window='后段')
        for start, end in ((1200, 1200), (1200, 3001), (-1, 100), (2000, 1000), ('1.5', 100)):
            with self.subTest(start=start, end=end):
                error = self.get('/listen', 400, recording_id='river', start_ms=start, end_ms=end)
                self.assertEqual(error['error']['code'], 'invalid_request')
        self.assertEqual(self.get('/listen', recording_id='river', window='后段'), initial)

    def test_v2_edge_end_for_public_registration_and_both_selectors(self):
        entry = {'recording_id': 'porch', 'duration_ms': 3000, 'source': 'oral-archive:porch',
                 'windows': {'末段': {'start_ms': 2000, 'end_ms': 3000}}}
        self.assertEqual(self.post('/recordings', 201, **entry), entry)
        self.assertEqual(self.post('/recordings', 409, **entry)['error']['code'], 'recording_exists')
        named = self.get('/listen', recording_id='porch', window='末段')
        direct = self.get('/listen', recording_id='porch', start_ms=2000, end_ms=3000)
        expected = {'recording_id': 'porch', 'source': 'oral-archive:porch', 'start_ms': 2000, 'end_ms': 3000}
        self.assertEqual(named, {**expected, 'window': '末段'})
        self.assertEqual(direct, {**expected, 'window': None})
        self.get('/listen', 400, recording_id='porch', start_ms=3000, end_ms=3000)
        self.get('/listen', 400, recording_id='porch', start_ms=2000, end_ms=3001)
        invalid = {**entry, 'recording_id': 'invalid', 'windows': {'末段': {'start_ms': True, 'end_ms': 3000}}}
        self.post('/recordings', 400, **invalid)
        self.get('/listen', 404, recording_id='invalid', window='末段')
