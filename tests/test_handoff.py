from tests import DeskCase, delete, locations, move, record, texts


class HandoffTests(DeskCase):
    def test_v7_blocked_issue_can_retry_after_resolve_and_receive(self):
        self.create()
        note = self.note(0, 1)
        rejected = self.issue(1, expected=409)['error']
        self.assertEqual(rejected['code'], 'required_notes_pending')
        self.assertEqual(rejected['note_ids'], [note['note_id']])
        self.get('/receipt', 404, bundle_id=1)
        self.receive(1, expected=404)
        self.resolve(note['note_id'])
        issue = self.issue(1)
        self.assertEqual((issue['bundle_id'], issue['first_issue_id']), (1, 'F1'))
        self.assertEqual(issue['manuscript'], self.read())
        self.assertEqual(self.get('/receipt', bundle_id=1), issue)
        self.receive(1, shift_id='unknown', expected=404)
        receipt = self.receive(1)
        self.assertEqual(self.receive(1), receipt)
        history = self.get('/shift', shift_id='evening', view='history')
        self.assertEqual(history['receipts'], [{**receipt, 'draft_id': 1, 'revision': 1, 'first_issue_id': 'F1'}])

    def test_v7_required_without_placement_remains_a_blocker(self):
        self.create()
        note = self.note(1, 2)
        self.save(1, delete('S1', 1, 2))
        self.assertEqual(self.get('/note', note_id=note['note_id'])['placement_status'], 'unplaced')
        self.assertEqual([n['note_id'] for n in self.get('/pending', draft_id=1)['notes']], [note['note_id']])
        rejected = self.issue(2, expected=409)['error']
        self.assertEqual(rejected['code'], 'required_notes_pending')
        self.assertEqual(rejected['note_ids'], [note['note_id']])
        self.get('/receipt', 404, bundle_id=1)
        self.resolve(note['note_id'], 'corrected')
        [archived] = self.issue(2)['manuscript']['notes']
        self.assertEqual(archived['note_id'], note['note_id'])
        self.assertEqual(archived['original'], note['original'])
        self.assertEqual(archived['result'], 'corrected')
        self.assertEqual(archived['placements'], [])

    def test_v7_distinct_receipts_use_bundle_number_for_the_same_draft(self):
        self.create()
        first = self.issue(1)
        self.save(1, record('S1', 1, '新词'))
        second = self.issue(2)
        receipts = [self.receive(bundle['bundle_id']) for bundle in (first, second)]
        self.assertNotEqual(receipts[0]['receipt_id'], receipts[1]['receipt_id'])
        for bundle, receipt in zip((first, second), receipts):
            self.assertEqual(self.receive(bundle['bundle_id']), receipt)
            self.assertEqual(self.get('/receipt', bundle_id=bundle['bundle_id']), bundle)
        history = self.get('/shift', shift_id='evening', view='history')['receipts']
        self.assertEqual([(r['bundle_id'], r['revision'], r['first_issue_id']) for r in history],
                         [(first['bundle_id'], 1, first['first_issue_id']),
                          (second['bundle_id'], 2, second['first_issue_id'])])

    def test_v7_queue_progress_tracks_issued_revision_and_new_work(self):
        self.claim()
        self.create()
        [task] = self.inbox()
        self.assertEqual((task['kind'], task['revision']), ('review_draft', 1))
        self.issue(1)
        self.assertEqual(self.inbox(), [])
        note = self.note(0, 1)
        [task] = self.inbox()
        self.assertEqual((task['kind'], task['note_id']), ('review_note', note['note_id']))
        self.resolve(note['note_id'])
        self.assertEqual(self.inbox(), [])
        self.save(1, record('S1', 1, '后文'))
        self.issue(1)
        [task] = self.inbox()
        self.assertEqual((task['kind'], task['revision']), ('review_draft', 2))
        self.issue(2)
        self.assertEqual(self.inbox(), [])

    def test_v7_shared_projection_is_selected_revision_with_current_resolution(self):
        self.create()
        self.save(1, move('S1', 1, 2, 'S2', 1))
        old = self.note(0, 2)
        newer = self.note(1, 2, base_revision=2, segment_id='S2', required=False)
        self.resolve(old['note_id'])
        current = self.read()
        current_bundle = self.issue(2)
        self.assertEqual(current_bundle['manuscript'], current)
        self.assertEqual(locations(current['notes'][0]), [('S1', 0, 1), ('S2', 1, 2)])
        historical = self.read(revision=1)
        [historical_note] = historical['notes']
        self.assertEqual(historical_note['note_id'], old['note_id'])
        self.assertEqual(historical_note['result'], 'confirmed')
        self.assertEqual(locations(historical_note), [('S1', 0, 2)])
        self.assertEqual(self.issue(1)['manuscript'], historical)
        self.assertEqual([n['note_id'] for n in self.get('/pending', draft_id=1)['notes']], [newer['note_id']])

    def test_v8_archive_is_unchanged_after_delete_and_restart(self):
        self.claim()
        self.create()
        note = self.note(1, 2, required=False)
        issued = self.issue(1)
        receipt = self.receive(issued['bundle_id'])
        self.save(1, delete('S1', 1, 2))
        self.resolve(note['note_id'])
        self.restart()
        current = self.read()
        self.assertEqual((current['revision'], texts(current)[0]), (2, ['桥', '石']))
        [projected] = current['notes']
        self.assertEqual(projected['placement_status'], 'unplaced')
        self.assertEqual(projected['original'], note['original'])
        self.assertEqual(projected['status'], 'resolved')
        self.assertEqual(self.get('/receipt', bundle_id=issued['bundle_id']), issued)
        self.assertEqual(issued['manuscript']['notes'][0]['status'], 'pending')
        self.assertEqual(self.receive(issued['bundle_id']), receipt)

    def test_v8_partial_then_none_preserves_frozen_double_fragment(self):
        self.create()
        self.save(1, move('S1', 1, 2, 'S2', 1), record('S1', 1, '灯'))
        note = self.note(0, 2)
        self.resolve(note['note_id'])
        issued = self.issue(2)
        [frozen] = issued['manuscript']['notes']
        self.assertEqual(locations(frozen), [('S1', 0, 1), ('S2', 1, 2)])
        self.save(2, delete('S2', 1, 2))
        [partial] = self.read()['notes']
        self.assertEqual(partial['note_id'], note['note_id'])
        self.assertEqual(locations(partial), [('S1', 0, 1)])
        self.save(3, delete('S1', 0, 1))
        self.restart()
        [gone] = self.read()['notes']
        self.assertEqual(gone['note_id'], note['note_id'])
        self.assertEqual(locations(gone), [])
        self.assertEqual(gone['placement_status'], 'unplaced')
        self.assertEqual(gone['original'], note['original'])
        self.assertEqual(self.get('/note', note_id=note['note_id']), gone)
        self.assertEqual(self.get('/receipt', bundle_id=issued['bundle_id']), issued)
