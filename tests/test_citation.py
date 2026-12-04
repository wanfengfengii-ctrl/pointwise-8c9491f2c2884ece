import json

from tests import DeskCase, delete, move, record, texts

RECORDINGS = str((__import__('pathlib').Path(__file__).resolve().parent.parent
                  / 'samples' / 'recordings.json'))


class CitationTests(DeskCase):
    def setup_draft(self):
        self.claim()
        self.post('/drafts', 201, recording_id='river', segments=[
            {'segment_id': 'S', 'source': {'start_ms': 0, 'end_ms': 4}, 'words': ['桥']},
            {'segment_id': 'T', 'source': {'start_ms': 4, 'end_ms': 8}, 'words': []},
        ])
        self.save(1, record('T', 0, '桥'))
        return self.read()

    def occurrences(self, draft_id=1, revision=None):
        return [word['occurrence_id']
                for segment in self.read(draft_id, revision)['segments']
                for word in segment['words']]

    def register(self, draft_id=1, revision=2):
        return self.post('/citations', 201, draft_id=draft_id, base_revision=revision,
                         occurrence_ids=self.occurrences(draft_id, revision))

    def use_policy(self, policy):
        seed_path = self.workspace / 'seed.json'
        seed_path.write_text(json.dumps({
            'recording_manifest': RECORDINGS,
            'stale_issue_policy': policy,
            'shifts': [{'shift_id': 'day', 'label': '日班'},
                       {'shift_id': 'evening', 'label': '晚班'}],
        }), encoding='utf-8')
        self.restart(seed_path)

    def test_register_lists_both_occurrences_under_one_shared_code(self):
        draft = self.setup_draft()
        info = self.register()
        self.assertEqual((info['draft_id'], info['citation_id'], info['citation_epoch']), (1, 1, 1))
        self.assertEqual(info['old_code_status'], 'shared')
        self.assertEqual(info['stale_issue_policy'], 'relabel')
        self.assertEqual(info['citations'][0]['short_code'], info['short_code'])
        self.assertEqual(info['citations'][1]['short_code'], info['short_code'])
        self.assertEqual([label['occurrence_id'] for label in info['citations']], self.occurrences())
        for label, segment in zip(info['citations'], draft['segments']):
            self.assertEqual(label['source'], segment['words'][0]['source'])
        self.assertEqual(self.get('/citations', citation_id=1), info)
        self.assertEqual(self.get('/citations', short_code=info['short_code']), info)
        self.assertEqual(self.read(), draft)

    def test_register_rejects_bad_input_and_duplicate_group(self):
        self.setup_draft()
        self.post('/citations', 400, draft_id=1, base_revision=2, occurrence_ids=['1:1'])
        self.post('/citations', 400, draft_id=1, base_revision=2, occurrence_ids=['1:1', '1:1'])
        self.post('/citations', 400, draft_id=1, base_revision=2, occurrence_ids=['1:1', '9:9'])
        self.post('/citations', 409, draft_id=1, base_revision=1, occurrence_ids=['1:1', '2:1'])
        self.post('/citations', 404, draft_id=9, base_revision=2, occurrence_ids=['1:1', '2:1'])
        self.register()
        self.post('/citations', 409, draft_id=1, base_revision=2, occurrence_ids=self.occurrences())
        self.assertEqual(self.get('/pending', draft_id=1)['notes'], [])
        self.get('/citations', 404, citation_id=9)
        self.get('/citations', 404, short_code='Q9')
        self.get('/citations', 400, citation_id=1, short_code='Q1')

    def test_split_retains_old_code_when_signed_only_once(self):
        self.setup_draft()
        info = self.register()
        first, second = info['citations'][0]['occurrence_id'], info['citations'][1]['occurrence_id']
        self.post('/issue', 201, draft_id=1, revision=1, citation_id=1, citation_epoch=1)
        split = self.post('/citation-splits', 200, citation_id=1)
        self.assertEqual((split['citation_epoch'], split['old_code_status']), (2, 'retained'))
        codes = {label['occurrence_id']: label['short_code'] for label in split['citations']}
        self.assertEqual(codes[first], info['short_code'])
        self.assertNotEqual(codes[second], info['short_code'])
        self.assertEqual(split['short_code'], info['short_code'])
        self.assertEqual(self.post('/citation-splits', 200, citation_id=1), split)
        self.assertEqual(self.get('/citations', short_code=info['short_code']), split)

    def test_split_marks_ambiguous_when_both_places_were_signed(self):
        self.setup_draft()
        info = self.register()
        self.post('/issue', 201, draft_id=1, revision=1, citation_id=1, citation_epoch=1)
        self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=1)
        split = self.post('/citation-splits', 200, citation_id=1)
        self.assertEqual(split['old_code_status'], 'ambiguous')
        codes = [label['short_code'] for label in split['citations']]
        self.assertEqual(len(set(codes)), 2)
        self.assertNotIn(info['short_code'], codes)
        self.assertEqual(self.get('/citations', short_code=info['short_code']), split)

    def test_split_retires_old_code_when_never_signed(self):
        self.setup_draft()
        info = self.register()
        split = self.post('/citation-splits', 200, citation_id=1)
        self.assertEqual(split['old_code_status'], 'retired')
        codes = [label['short_code'] for label in split['citations']]
        self.assertEqual(len(set(codes)), 2)
        self.assertNotIn(info['short_code'], codes)
        self.assertEqual(self.get('/citations', short_code=info['short_code']), split)

    def test_normal_proof_with_same_word_is_not_a_use(self):
        self.setup_draft()
        self.register()
        self.post('/issue', 201, draft_id=1, revision=2)
        self.post('/issue', 201, draft_id=1, revision=1)
        self.assertEqual(self.post('/citation-splits', 200, citation_id=1)['old_code_status'], 'retired')

    def test_cited_issue_lists_only_registered_occurrences_present(self):
        self.setup_draft()
        info = self.register()
        bundle = self.post('/issue', 201, draft_id=1, revision=1, citation_id=1, citation_epoch=1)
        self.assertEqual(bundle['manuscript']['citation_id'], 1)
        [label] = bundle['manuscript']['citations']
        self.assertEqual(label, info['citations'][0])
        both = self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=1)
        self.assertEqual([label['occurrence_id'] for label in both['manuscript']['citations']],
                         [label['occurrence_id'] for label in info['citations']])
        self.assertEqual(self.get('/receipt', bundle_id=bundle['bundle_id']), bundle)
        receipt = self.receive(bundle['bundle_id'])
        self.assertEqual(self.receive(bundle['bundle_id']), receipt)
        self.assertEqual(self.get('/shift', shift_id='evening', view='history')['receipts'][0]['bundle_id'],
                         bundle['bundle_id'])

    def test_reissued_old_bundle_keeps_frozen_codes_after_split(self):
        self.setup_draft()
        self.register()
        old = self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=1)
        self.post('/citation-splits', 200, citation_id=1)
        self.assertEqual(self.get('/receipt', bundle_id=old['bundle_id']), old)

    def test_exact_policy_rejects_stale_epoch_that_needs_change(self):
        self.setup_draft()
        info = self.register()
        self.post('/issue', 201, draft_id=1, revision=1, citation_id=1, citation_epoch=1)
        self.post('/citation-splits', 200, citation_id=1)
        self.use_policy('exact')
        before = self.get('/shift', shift_id='day')
        error = self.post('/issue', 409, draft_id=1, revision=2, citation_id=1, citation_epoch=1)['error']
        self.assertEqual(error['code'], 'stale_citation_epoch')
        self.assertEqual(error['citation_epoch'], 2)
        self.assertEqual({label['occurrence_id'] for label in error['citations']},
                         {label['occurrence_id'] for label in info['citations']})
        self.get('/receipt', 404, bundle_id=2)
        self.assertEqual(self.get('/shift', shift_id='day'), before)
        current = self.get('/citations', citation_id=1)
        issued = self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=2)
        self.assertEqual([label['short_code'] for label in issued['manuscript']['citations']],
                         [label['short_code'] for label in current['citations']])

    def test_exact_policy_allows_old_epoch_that_still_redeems_all_labels(self):
        self.setup_draft()
        info = self.register()
        self.use_policy('exact')
        bundle = self.post('/issue', 201, draft_id=1, revision=1, citation_id=1, citation_epoch=1)
        self.assertEqual([label['short_code'] for label in bundle['manuscript']['citations']],
                         [info['short_code']])

    def test_relabel_policy_signs_requested_revision_with_current_codes_and_changes(self):
        self.setup_draft()
        info = self.register()
        self.post('/issue', 201, draft_id=1, revision=1, citation_id=1, citation_epoch=1)
        self.post('/citation-splits', 200, citation_id=1)
        current = self.get('/citations', citation_id=1)
        bundle = self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=1)
        self.assertEqual([label['short_code'] for label in bundle['manuscript']['citations']],
                         [label['short_code'] for label in current['citations']])
        retained = [label for label in current['citations'] if label['short_code'] == info['short_code']]
        self.assertEqual(len(retained), 1)
        changed = {change['occurrence_id']: change for change in bundle['manuscript']['citation_changes']}
        self.assertEqual(set(changed), {label['occurrence_id'] for label in current['citations']}
                         - {retained[0]['occurrence_id']})
        self.assertEqual(changed[list(changed)[0]]['old_short_code'], info['short_code'])
        self.assertEqual(self.get('/receipt', bundle_id=bundle['bundle_id']), bundle)

    def test_cited_issue_counts_as_use_and_reuses_occurrence_through_move(self):
        self.setup_draft()
        self.register()
        self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=1)
        self.post('/citation-splits', 200, citation_id=1)
        current = {label['occurrence_id']: label['short_code']
                   for label in self.get('/citations', citation_id=1)['citations']}
        self.save(2, move('T', 0, 1, 'S', 1))
        self.assertEqual(texts(self.read()), [['桥', '桥'], []])
        bundle = self.post('/issue', 201, draft_id=1, revision=3, citation_id=1, citation_epoch=2)
        labels = {label['occurrence_id']: label['short_code'] for label in bundle['manuscript']['citations']}
        self.assertEqual(labels, current)

    def test_cited_issue_ignores_rerecorded_same_text(self):
        self.setup_draft()
        info = self.register()
        self.save(2, delete('S', 0, 1), record('S', 0, '桥'))
        bundle = self.post('/issue', 201, draft_id=1, revision=3, citation_id=1, citation_epoch=1)
        [label] = bundle['manuscript']['citations']
        self.assertEqual(label, info['citations'][1])

    def test_cited_issue_still_obeys_blocking_notes_and_bundle_numbering(self):
        self.setup_draft()
        self.register()
        note = self.note(0, 1, base_revision=2, segment_id='S', required=True)
        rejected = self.post('/issue', 409, draft_id=1, revision=2, citation_id=1, citation_epoch=1)['error']
        self.assertEqual(rejected['code'], 'required_notes_pending')
        self.assertEqual(rejected['note_ids'], [note['note_id']])
        self.get('/receipt', 404, bundle_id=1)
        self.resolve(note['note_id'])
        bundle = self.post('/issue', 201, draft_id=1, revision=2, citation_id=1, citation_epoch=1)
        self.assertEqual(bundle['bundle_id'], 1)
        manuscript = dict(bundle['manuscript'])
        self.assertEqual(manuscript.pop('citation_id'), 1)
        self.assertEqual(len(manuscript.pop('citations')), 2)
        self.assertEqual(manuscript, self.read())

    def test_cited_issue_rejects_foreign_citation_and_unknown_fields(self):
        self.setup_draft()
        self.register()
        other = self.create()['draft_id']
        self.post('/issue', 400, draft_id=other, revision=1, citation_id=1, citation_epoch=1)
        self.post('/issue', 400, draft_id=1, revision=1, citation_id=1)
        self.post('/issue', 400, draft_id=1, revision=1, citation_epoch=1)
        self.post('/issue', 404, draft_id=1, revision=1, citation_id=9, citation_epoch=1)
        epoch = self.post('/issue', 409, draft_id=1, revision=1, citation_id=1, citation_epoch=3)['error']
        self.assertEqual(epoch['code'], 'invalid_citation_epoch')
        self.assertEqual(epoch['citation_epoch'], 1)
