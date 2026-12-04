from tests import DeskCase, locations, record


class ReviewTests(DeskCase):
    def test_v4_invalid_historical_selection_cannot_create_work(self):
        self.claim()
        self.create([{'segment_id': 'S1', 'source': {'window': '开场'}, 'words': ['桥', '灯']}])
        self.save(1, record('S1', 2, '后录'))
        before = self.inbox()
        for start, end in ((1, 3), (1, 1), (-1, 1), (True, 2)):
            with self.subTest(start=start, end=end):
                error = self.note(start, end, expected=400)
                self.assertEqual(error['error']['code'], 'invalid_request')
        self.note(0, 1, segment_id='missing', expected=400)
        self.note(0, 1, base_revision=9, expected=404)
        self.assertEqual(self.inbox(), before)
        self.assertEqual(self.get('/pending', draft_id=1)['notes'], [])
        self.assertEqual(self.read()['notes'], [])
        self.get('/note', 404, note_id=1)
        self.assertEqual(self.note(1, 2)['note_id'], 1)

    def test_v5_contiguous_note_can_be_checked_against_recording_and_resolved(self):
        self.create()
        note = self.note(0, 2)
        self.assertEqual(note['status'], 'pending')
        self.assertEqual(locations(note), [('S1', 0, 2)])
        self.assertEqual([word['text'] for word in note['placements'][0]['words']], ['桥', '灯'])
        self.assertEqual(note['original']['source'], self.get('/listen', recording_id='river', window='开场'))
        self.assertEqual(self.get('/note', note_id=note['note_id']), note)
        self.assertEqual(self.read(revision=1)['notes'], [note])
        resolved = self.resolve(note['note_id'])
        self.assertEqual(resolved['status'], 'resolved')
        [live] = self.read()['notes']
        self.assertEqual(live['note_id'], note['note_id'])
        self.assertEqual(live['original'], note['original'])
        self.assertEqual(locations(live), [('S1', 0, 2)])
        self.assertEqual(self.get('/pending', draft_id=1)['notes'], [])

    def test_v5_resolve_once_accepts_same_result_and_rejects_conflict(self):
        self.create()
        note = self.note(1, 2)
        note_id = note['note_id']
        self.assertEqual([n['note_id'] for n in self.get('/pending', draft_id=1)['notes']], [note_id])
        resolved = self.resolve(note_id, 'corrected')
        self.assertEqual(resolved['result'], 'corrected')
        self.assertEqual(self.resolve(note_id, 'corrected'), resolved)
        self.assertEqual(self.resolve(note_id, 'confirmed', 409)['error']['code'], 'resolution_conflict')
        self.resolve(99, expected=404)
        self.resolve(note_id, 'unknown', 400)
        self.assertEqual(self.get('/note', note_id=note_id)['result'], 'corrected')
        self.assertEqual(self.get('/pending', draft_id=1)['notes'], [])
