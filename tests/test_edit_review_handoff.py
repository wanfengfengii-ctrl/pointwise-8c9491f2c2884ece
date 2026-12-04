from tests import DeskCase, delete, locations, move, record, texts


class EditReviewHandoffTests(DeskCase):
    def test_v6_old_selection_follows_moved_word_excluding_repeat_and_rerecording(self):
        self.create()
        original = self.read(revision=1)
        first_bridge, lamp = original['segments'][0]['words'][:2]
        other_bridge = original['segments'][1]['words'][0]
        self.save(1, move('S1', 1, 2, 'S2', 1), record('S1', 1, '灯'))
        note = self.note(0, 2)
        self.assertEqual(locations(note), [('S1', 0, 1), ('S2', 1, 2)])
        self.assertEqual([part['words'] for part in note['placements']], [[first_bridge], [lamp]])
        live = self.read()
        self.assertNotEqual(live['segments'][0]['words'][1]['occurrence_id'], lamp['occurrence_id'])
        self.assertNotEqual(first_bridge['occurrence_id'], other_bridge['occurrence_id'])
        self.assertEqual(live['notes'], [note])
        self.resolve(note['note_id'])
        issue = self.issue(2)
        self.assertEqual(issue['manuscript'], self.read())
        self.assertEqual(self.get('/receipt', bundle_id=issue['bundle_id']), issue)

    def test_v6_identity_only_separates_moved_from_replaced_single_word(self):
        moved = self.create()['draft_id']
        replaced = self.create()['draft_id']
        self.save(1, move('S1', 1, 2, 'S2', 1), record('S1', 1, '灯'), draft_id=moved)
        self.save(1, delete('S1', 1, 2), record('S1', 1, '灯'), record('S2', 1, '灯'), draft_id=replaced)
        moved_note = self.note(1, 2, draft_id=moved)
        replaced_note = self.note(1, 2, draft_id=replaced)
        self.assertEqual(texts(self.read(moved)), texts(self.read(replaced)))
        self.assertEqual(locations(moved_note), [('S2', 1, 2)])
        self.assertEqual(moved_note['placements'][0]['words'][0]['source']['window'], '开场')
        self.assertEqual(replaced_note['placement_status'], 'unplaced')
        self.assertEqual(locations(replaced_note), [])
        self.assertEqual(self.read(moved)['notes'], [moved_note])
        self.assertEqual(self.read(replaced)['notes'], [replaced_note])

    def test_v6_fragment_consumer_keeps_one_note_for_disjoint_segments(self):
        self.create()
        self.save(1, move('S1', 1, 2, 'S2', 1))
        note = self.note(0, 2)
        self.assertEqual(locations(note), [('S1', 0, 1), ('S2', 1, 2)])
        self.assertEqual([part['words'][0]['text'] for part in note['placements']], ['桥', '灯'])
        self.assertEqual(self.read()['notes'], [note])
        self.assertEqual([item['note_id'] for item in self.get('/pending', draft_id=1)['notes']], [note['note_id']])

    def test_v6_same_segment_gap_stays_out_of_placement(self):
        self.create()
        note = self.note(0, 2)
        self.assertEqual(locations(note), [('S1', 0, 2)])
        self.save(1, move('S1', 1, 2, 'S1', 2))
        [projected] = self.read()['notes']
        self.assertEqual(projected['note_id'], note['note_id'])
        self.assertEqual(locations(projected), [('S1', 0, 1), ('S1', 2, 3)])
        self.assertEqual([word['text'] for part in projected['placements'] for word in part['words']], ['桥', '灯'])

    def test_v6_same_text_histories_produce_different_frozen_placements(self):
        segments = [
            {'segment_id': 'S1', 'source': {'window': '开场'}, 'words': ['桥', '灯', '石']},
            {'segment_id': 'S2', 'source': {'window': '开场'}, 'words': ['桥', '岸']},
            {'segment_id': 'S3', 'source': {'window': '开场'}, 'words': ['尾']},
        ]
        moved = self.create(segments)['draft_id']
        replaced = self.create(segments)['draft_id']
        self.save(1, move('S1', 1, 2, 'S3', 1), draft_id=moved)
        self.save(2, move('S3', 1, 2, 'S2', 1), draft_id=moved)
        self.save(3, record('S1', 1, '灯'), draft_id=moved)
        self.save(1, delete('S1', 1, 2), draft_id=replaced)
        self.save(2, record('S1', 1, '灯'), draft_id=replaced)
        self.save(3, record('S2', 1, '灯'), draft_id=replaced)
        expected_text = [['桥', '灯', '石'], ['桥', '灯', '岸'], ['尾']]
        for draft_id, expected in ((moved, [('S1', 0, 1), ('S2', 1, 2)]), (replaced, [('S1', 0, 1)])):
            with self.subTest(draft_id=draft_id):
                self.assertEqual(texts(self.read(draft_id)), expected_text)
                submitted = self.note(0, 2, draft_id=draft_id)
                self.assertEqual(locations(submitted), expected)
                self.assertEqual(self.read(draft_id)['notes'], [submitted])
                self.resolve(submitted['note_id'])
                issued = self.issue(4, draft_id=draft_id)
                [archived] = self.get('/receipt', bundle_id=issued['bundle_id'])['manuscript']['notes']
                self.assertEqual(archived['note_id'], submitted['note_id'])
                self.assertEqual(locations(archived), expected)
                self.assertEqual(issued['manuscript'], self.read(draft_id))
