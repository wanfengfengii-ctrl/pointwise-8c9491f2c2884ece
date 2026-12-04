from tests import DeskCase, delete, move, record, texts


class RevisionTests(DeskCase):
    def test_v3_stale_save_cannot_publish_another_revision(self):
        self.create()
        initial = self.read()
        self.assertEqual(self.save(1, record('S1', 1, '首录')), {'draft_id': 1, 'revision': 2})
        conflict = self.save(1, record('S1', 1, '迟到'), expected=409)
        self.assertEqual(conflict['error']['code'], 'stale_revision')
        self.assertEqual(conflict['error']['current_revision'], 2)
        self.assertEqual(self.read(revision=1), initial)
        self.assertEqual(texts(self.read())[0], ['桥', '首录', '灯', '石'])
        self.assertEqual(self.read()['revision'], 2)
        self.get('/draft', 404, draft_id=1, revision=3)

    def test_v3_atomic_rollback_after_valid_edit_and_bad_destination(self):
        self.create()
        initial = self.read()
        error = self.save(1, delete('S2', 1, 2), move('S1', 1, 2, 'S2', 2), expected=400)
        self.assertEqual(error['error']['code'], 'invalid_request')
        self.assertEqual(self.read(), initial)
        self.assertEqual(self.read(revision=1), initial)
        self.get('/draft', 404, draft_id=1, revision=2)
        self.assertEqual(self.save(1, move('S1', 1, 2, 'S2', 2))['revision'], 2)
        self.assertEqual(texts(self.read()), [['桥', '石'], ['桥', '岸', '灯'], ['尾']])

    def test_same_segment_insertion_uses_positions_after_removal(self):
        self.create()
        first_word = self.read()['segments'][0]['words'][0]
        self.save(1, move('S1', 0, 1, 'S1', 2))
        view = self.read()
        self.assertEqual(texts(view)[0], ['灯', '石', '桥'])
        self.assertEqual(view['segments'][0]['words'][2], first_word)
