"""Headless tests for session and permanent note-pair ignore behavior (no Qt/Anki)."""
import unittest

from ignore_state import (
    IgnoreState,
    extract_checked_pairs,
    filter_matches,
    partition_restored_pairs,
    recompute_overlap,
)


class IgnoreStateTests(unittest.TestCase):
    def test_session_ignore_is_symmetric_and_never_persists(self):
        persisted = [[10, 20]]
        writes = []

        def load_perm():
            return list(persisted)

        def save_perm(pairs):
            writes.append(pairs)
            persisted[:] = pairs

        state = IgnoreState(load_permanent=load_perm, save_permanent=save_perm)

        added = state.ignore_session([(5, 2), (2, 5)])

        self.assertEqual(added, {(2, 5)})
        self.assertEqual(writes, [])
        self.assertEqual(state.session_pairs(), [[2, 5]])
        self.assertEqual(state.permanent_pairs(), [[10, 20]])
        self.assertEqual(state.effective_pairs(), {(2, 5), (10, 20)})
        self.assertEqual(state.session_count(), 1)
        self.assertEqual(state.permanent_count(), 1)

    def test_permanent_ignore_persists_and_supersedes_session_duplicates(self):
        persisted = [[10, 20]]
        writes = []

        state = IgnoreState(
            load_permanent=lambda: list(persisted),
            save_permanent=lambda pairs: (writes.append(pairs), persisted.__setitem__(slice(None), pairs)),
        )
        state.ignore_session([(3, 1), (4, 2)])
        self.assertEqual(state.session_count(), 2)

        added = state.ignore_permanent([(1, 3), (7, 6)])

        self.assertEqual(added, {(1, 3), (6, 7)})
        self.assertEqual(persisted, [[1, 3], [6, 7], [10, 20]])
        self.assertEqual(len(writes), 1)
        # (1, 3) is promoted out of session ignores so it is not double-counted or undone.
        self.assertEqual(state.session_pairs(), [[2, 4]])
        self.assertEqual(state.session_count(), 1)
        self.assertEqual(state.permanent_count(), 3)

    def test_lifo_session_undo_never_undoes_permanent_ignores(self):
        persisted = []
        state = IgnoreState(
            load_permanent=lambda: list(persisted),
            save_permanent=lambda pairs: persisted.__setitem__(slice(None), pairs),
        )
        self.assertFalse(state.can_undo_session())

        state.ignore_session([(1, 2)])
        state.ignore_permanent([(5, 6)])
        state.ignore_session([(3, 4), (7, 8)])
        self.assertTrue(state.can_undo_session())

        restored_first = state.undo_last_session()
        self.assertEqual(restored_first, {(3, 4), (7, 8)})
        self.assertEqual(state.session_pairs(), [[1, 2]])
        self.assertEqual(state.permanent_pairs(), [[5, 6]])
        self.assertTrue(state.can_undo_session())

        restored_second = state.undo_last_session()
        self.assertEqual(restored_second, {(1, 2)})
        self.assertEqual(state.session_pairs(), [])
        self.assertEqual(state.permanent_pairs(), [[5, 6]])
        self.assertFalse(state.can_undo_session())
        self.assertEqual(state.undo_last_session(), set())

    def test_clear_session_and_permanent_are_independent_and_profile_reset_clears_session(self):
        persisted = [[1, 2]]
        writes = []
        state = IgnoreState(
            load_permanent=lambda: list(persisted),
            save_permanent=lambda pairs: (writes.append(pairs), persisted.__setitem__(slice(None), pairs)),
        )
        state.ignore_session([(3, 4)])

        cleared_session = state.clear_session()
        self.assertEqual(cleared_session, {(3, 4)})
        self.assertEqual(state.session_count(), 0)
        self.assertFalse(state.can_undo_session())
        self.assertEqual(persisted, [[1, 2]])
        self.assertEqual(writes, [])

        state.ignore_session([(8, 9)])
        state.reset_profile_session()
        self.assertEqual(state.session_count(), 0)
        self.assertFalse(state.can_undo_session())
        self.assertEqual(persisted, [[1, 2]])
        self.assertEqual(writes, [])

        state.ignore_session([(11, 12)])
        cleared_perm = state.clear_permanent()
        self.assertEqual(cleared_perm, 1)
        self.assertEqual(persisted, [])
        self.assertEqual(state.session_pairs(), [[11, 12]])

    def test_promoting_last_session_pair_to_permanent_prunes_empty_undo_frame(self):
        persisted = []
        state = IgnoreState(
            load_permanent=lambda: list(persisted),
            save_permanent=lambda pairs: persisted.__setitem__(slice(None), pairs),
        )
        state.ignore_session([(1, 2)])
        self.assertTrue(state.can_undo_session())

        state.ignore_permanent([(2, 1)])
        self.assertFalse(state.can_undo_session())
        self.assertEqual(state.session_count(), 0)
        self.assertEqual(state.undo_last_session(), set())

    def test_checked_pair_extraction_requires_both_notes_checked(self):
        group = {
            'value': 'same',
            'matches': [
                {'left_note_id': 1, 'right_note_id': 3},
                {'left_note_id': 1, 'right_note_id': 4},
                {'left_note_id': 3, 'right_note_id': 4},
            ],
        }
        self.assertEqual(extract_checked_pairs([(group, {1})]), set())
        self.assertEqual(extract_checked_pairs([(group, {1, 4})]), {(1, 4)})
        self.assertEqual(extract_checked_pairs([(group, {1, 3, 4})]), {(1, 3), (1, 4), (3, 4)})

    def test_non_destructive_snapshot_filtering_overlap_and_cross_scan_partition(self):
        raw_matches = [
            {'left_note_id': 1, 'right_note_id': 3, 'value': 'same'},
            {'left_note_id': 1, 'right_note_id': 4, 'value': 'same'},
            {'left_note_id': 2, 'right_note_id': 3, 'value': 'same'},
        ]
        metadata = {
            1: {'sources': [0]},
            2: {'sources': [0]},
            3: {'sources': [1]},
            4: {'sources': [1]},
        }
        statistics = [{'notes': 2}, {'notes': 2}]

        state = IgnoreState()
        state.ignore_session([(1, 3), (1, 4)])

        active, overlap = state.apply_to_snapshot(raw_matches, metadata, statistics)
        self.assertEqual([(m['left_note_id'], m['right_note_id']) for m in active], [(2, 3)])
        self.assertEqual(overlap, [
            {'notes': 2, 'matched': 1, 'percent': 50.0},
            {'notes': 2, 'matched': 1, 'percent': 50.0},
        ])
        # Original snapshot list was not mutated.
        self.assertEqual(len(raw_matches), 3)

        # Undo restores both pairs in snapshot.
        restored = state.undo_last_session()
        in_snap, prior_excluded = partition_restored_pairs(restored, raw_matches)
        self.assertEqual(in_snap, {(1, 3), (1, 4)})
        self.assertEqual(prior_excluded, set())

        active_after, overlap_after = state.apply_to_snapshot(raw_matches, metadata, statistics)
        self.assertEqual(len(active_after), 3)
        self.assertEqual(overlap_after, [
            {'notes': 2, 'matched': 2, 'percent': 100.0},
            {'notes': 2, 'matched': 2, 'percent': 100.0},
        ])

        # Pair (9, 10) was excluded before this scan ran and is absent from raw_matches.
        in_snap2, prior_excluded2 = partition_restored_pairs({(1, 3), (9, 10)}, raw_matches)
        self.assertEqual(in_snap2, {(1, 3)})
        self.assertEqual(prior_excluded2, {(9, 10)})

    def test_subscribers_notified_on_state_changes_and_can_unsubscribe(self):
        persisted = []
        state = IgnoreState(
            load_permanent=lambda: list(persisted),
            save_permanent=lambda pairs: persisted.__setitem__(slice(None), pairs),
        )
        events = []
        listener = lambda: events.append('changed')
        state.subscribe(listener)

        state.ignore_session([(1, 2)])
        state.undo_last_session()
        state.ignore_session([(3, 4)])
        state.clear_session()
        state.ignore_permanent([(5, 6)])
        state.clear_permanent()
        self.assertEqual(len(events), 6)

        state.unsubscribe(listener)
        state.ignore_session([(7, 8)])
        self.assertEqual(len(events), 6)




if __name__ == '__main__':
    unittest.main()
