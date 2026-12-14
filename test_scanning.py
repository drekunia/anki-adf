"""Regression checks without a running Anki installation."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
import tempfile
import csv
from threading import Event
from duplicate_core import analyze, group_matches, groups_losing_all_notes, normalize, prune_deleted_notes, ScanCancelled, tag_targets, save_report
from ignore_state import IgnoreState

# Load the service under a test-only package without executing the Anki UI entrypoint.
package = types.ModuleType('_checker_tests')
package.__path__ = [str(Path(__file__).parent)]
sys.modules['_checker_tests'] = package
import config_model
import duplicate_core
sys.modules['_checker_tests.config_model'] = config_model
sys.modules['_checker_tests.duplicate_core'] = duplicate_core
spec = importlib.util.spec_from_file_location('_checker_tests.scan_service', Path(__file__).with_name('scan_service.py'))
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)
sys.modules['_checker_tests.scan_service'] = service
live_spec = importlib.util.spec_from_file_location('_checker_tests.live_index', Path(__file__).with_name('live_index.py'))
live_service = importlib.util.module_from_spec(live_spec)
live_spec.loader.exec_module(live_service)

class Note:
    def __init__(self, nid, fields, model, did, card_reps=None):
        self.id, self.fields, self.model, self.did = nid, fields, model, did
        self.tags = []
        self.card_reps = list(card_reps) if card_reps is not None else [0]
    def note_type(self):
        return {'name': self.model}
    def items(self):
        return self.fields.items()
    def cards(self):
        return [types.SimpleNamespace(did=self.did, reps=reps) for reps in self.card_reps]

class Collection:
    def __init__(self):
        self.notes = {
            1: Note(1, {'Expression': 'same', 'ExpressionReading': 'a'}, 'Kiku', 1),
            2: Note(2, {'Expression': 'same', 'ExpressionReading': 'b'}, 'Kiku', 1),
            3: Note(3, {'Word': 'same', 'WordReading': 'a'}, 'Kaishi', 2),
            4: Note(4, {'Word': 'same', 'WordReading': 'a'}, 'Kaishi', 2),
        }
        self.decks = types.SimpleNamespace(name=lambda did: {1: 'A', 2: 'B'}[did])
    def find_notes(self, query):
        notes = list(self.notes.values())
        if 'deck:"A"' in query and ' or ' not in query: notes = [n for n in notes if n.did == 1]
        if 'deck:"B"' in query and ' or ' not in query: notes = [n for n in notes if n.did == 2]
        for name in ('Kiku', 'Kaishi'):
            if f'note:"{name}"' in query: notes = [n for n in notes if n.model == name]
        if '-is:suspended' in query: notes = [n for n in notes if n.id != 2]
        elif 'is:suspended' in query: notes = [n for n in notes if n.id == 2]
        if 'is:buried' in query: notes = [n for n in notes if n.id == 4]
        if 'nid:' in query:
            wanted = int(query.split('nid:')[-1].strip())
            notes = [n for n in notes if n.id == wanted]
        return [n.id for n in notes]
    def get_note(self, nid): return self.notes[nid]
    def remove_notes(self, ids):
        for nid in ids:
            self.notes.pop(nid, None)


def config(operation='collection', mode='cross'):
    return {'operation': operation, 'mode': mode, 'sources': [
        {'model': 'Kiku', 'field': 'Expression', 'deck': None},
        {'model': 'Kaishi', 'field': 'Word', 'deck': None}]}

class ScanTests(unittest.TestCase):
    def test_cross_excludes_within_source(self):
        result = service.scan_collection(Collection(), config())
        self.assertEqual(len(result['matches']), 4)
        self.assertTrue(all(m['left_note_id'] <= 2 and m['right_note_id'] >= 3 for m in result['matches']))

    def test_all_combinations_includes_within_source(self):
        self.assertEqual(len(service.scan_collection(Collection(), config(mode='all'))['matches']), 6)

    def test_selected_within_respects_manual_fields(self):
        result = service.scan_collection(Collection(), config('within'), [1, 3])
        self.assertEqual(len(result['matches']), 1)
        self.assertEqual(result['note_count'], 2)

    def test_selected_against_only_pairs_touching_selection(self):
        result = service.scan_collection(Collection(), config('against', 'all'), [1])
        self.assertEqual(len(result['matches']), 3)
        self.assertTrue(all(1 in (m['left_note_id'], m['right_note_id']) for m in result['matches']))

    def test_against_no_participating_selected_notes(self):
        self.assertEqual(service.scan_collection(Collection(), config('against'), [99])['matches'], [])

    def test_selected_against_keeps_selected_selected_pairs(self):
        pairs = {(m['left_note_id'], m['right_note_id'])
                 for m in service.scan_collection(Collection(), config('against'), [1, 3])['matches']}
        self.assertEqual(pairs, {(1, 3), (1, 4)})

    def test_global_deck_intersects_source_filters(self):
        value = config()
        value['deck'] = 'A'
        self.assertEqual(service.scan_collection(Collection(), value)['matches'], [])

    def test_single_source_and_inactive(self):
        value = config(mode='all')
        value['sources'] = value['sources'][:1]
        self.assertEqual(len(service.scan_collection(Collection(), value)['matches']), 1)
        value['exclude_inactive'] = True
        self.assertEqual(service.scan_collection(Collection(), value)['matches'], [])

    def test_group_unique_notes_and_mismatch(self):
        result = service.scan_collection(Collection(), config(mode='all'))
        groups = group_matches(result['matches'])
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]['notes']), 4)
        self.assertIn('reading-mismatch', groups[0]['statuses'])
        self.assertEqual(tag_targets(result['matches']), [1, 3, 4])
        self.assertEqual(tag_targets(result['matches'], include_reading=True), [1, 2, 3, 4])

    def test_preview_counts_and_normalization(self):
        result = service.scan_collection(Collection(), config(), preview=True)
        self.assertEqual(result['counts'], [2, 2])
        self.assertEqual(result['samples'][0], ('same', 'same'))

    def test_overlapping_sources_do_not_repeat_pair(self):
        value = config()
        value['sources'][1] = dict(value['sources'][0])
        self.assertEqual(len(service.scan_collection(Collection(), value)['matches']), 1)

    def test_cancel(self):
        cancel = Event()
        cancel.set()
        with self.assertRaises(ScanCancelled):
            service.scan_collection(Collection(), config(), cancel=cancel)

    def test_normalization_options(self):
        value = ' <ruby>食<rt>しょく</rt></ruby>  '
        self.assertEqual(normalize(value), '食')
        self.assertEqual(normalize(value, {'unicode': False, 'html': False, 'whitespace': False}), value)
        self.assertEqual(normalize('e\u0301'), 'é')

    def test_quotes(self):
        self.assertEqual(service.quoted('A"B\\C'), '"A\\"B\\\\C"')

class NewBehaviorTests(unittest.TestCase):
    def test_missing_reading_requires_opt_in(self):
        col = Collection()
        col.notes[3].fields['WordReading'] = ''
        value = config('within')
        result = service.scan_collection(col, value, [1, 3])
        self.assertEqual(result['matches'][0]['status'], 'missing-reading')
        self.assertEqual(tag_targets(result['matches']), [])
        self.assertEqual(tag_targets(result['matches'], include_missing=True), [1, 3])

    def test_normalized_match(self):
        col = Collection()
        col.notes[3].fields['Word'] = ' <b>same</b> '
        result = service.scan_collection(col, config('within'), [1, 3])
        self.assertEqual(result['matches'][0]['status'], 'normalized-match')
        self.assertEqual(tag_targets(result['matches']), [1, 3])

    def test_suspended_and_buried_are_note_exclusions(self):
        value = config(mode='all')
        value.update(exclude_suspended=True, exclude_buried=True)
        result = service.scan_collection(Collection(), value)
        self.assertEqual(result['note_count'], 2)
        self.assertEqual([(m['left_note_id'], m['right_note_id']) for m in result['matches']], [(1, 3)])

    def test_global_multiple_decks_union(self):
        value = config(operation='decks')
        value['decks'] = ['A', 'B']
        self.assertEqual(len(service.scan_collection(Collection(), value)['matches']), 4)

    def test_preview_nonempty_and_unique_counts(self):
        col = Collection()
        col.notes[2].fields['Expression'] = ''
        result = service.scan_collection(col, config(), preview=True)
        self.assertEqual(result['statistics'][0]['notes'], 2)
        self.assertEqual(result['statistics'][0]['nonempty'], 1)
        self.assertEqual(result['statistics'][0]['unique'], 1)

    def test_ignore_pair_is_symmetric_and_value_independent(self):
        value = config()
        value['ignored_pairs'] = [[3, 1]]
        pairs = {(m['left_note_id'], m['right_note_id']) for m in service.scan_collection(Collection(), value)['matches']}
        self.assertNotIn((1, 3), pairs)
        self.assertIn((1, 4), pairs)

    def test_source_target_uses_source_not_just_field_name(self):
        result = service.scan_collection(Collection(), config())
        self.assertEqual(tag_targets(result['matches'], only_source=1), [3, 4])
        self.assertEqual(tag_targets(result['matches'], only_source=0), [1])

    def test_csv_keeps_working_with_source_metadata(self):
        result = service.scan_collection(Collection(), config())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'export.csv'
            save_report(path, result['matches'])
            with path.open(encoding='utf-8-sig', newline='') as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 4)

    def test_metadata_preserves_note_fields_tags_and_all_decks(self):
        col = Collection()
        col.notes[1].cards = lambda: [types.SimpleNamespace(did=1), types.SimpleNamespace(did=2)]
        col.notes[1].tags = ['known']
        result = service.scan_collection(col, config())
        self.assertEqual(result['metadata'][1]['decks'], ['A', 'B'])
        self.assertEqual(result['metadata'][1]['tags'], ['known'])
        self.assertEqual(result['metadata'][1]['fields']['Expression'], 'same')

    def test_live_index_only_reads_new_note_and_matching_buckets(self):
        col = Collection()
        index = live_service.LiveIndex()
        value = config('against')
        index.scan(col, value, 1)
        original = col.get_note
        reads = []
        col.get_note = lambda nid: (reads.append(nid), original(nid))[1]
        col.notes[5] = Note(5, {'Expression': 'unique', 'ExpressionReading': 'u'}, 'Kiku', 1)
        result = index.scan(col, value, 5)
        self.assertEqual(result['matches'], [])
        self.assertEqual(set(reads), {5})
        self.assertEqual(result['note_count'], 5)

    def test_live_index_invalidation_reflects_edits(self):
        col = Collection()
        value, index = config('against'), live_service.LiveIndex()
        index.scan(col, value, 1)
        col.notes[3].fields['Word'] = 'changed'
        index.invalidate()
        result = index.scan(col, value, 1)
        self.assertFalse(any(m['right_note_id'] == 3 for m in result['matches']))

    def test_live_new_note_finds_existing_notes(self):
        col = Collection()
        value, index = config('against'), live_service.LiveIndex()
        index.scan(col, value, 1)
        col.notes[5] = Note(5, {'Expression': 'same', 'ExpressionReading': 'a'}, 'Kiku', 1)
        result = index.scan(col, value, 5)
        pairs = {(m['left_note_id'], m['right_note_id']) for m in result['matches']}
        self.assertEqual(pairs, {(3, 5), (4, 5)})

    def test_scan_accepts_explicit_ignored_without_leaking_into_result_config(self):
        value = config()
        value['ignored_pairs'] = [[1, 3]]
        result = service.scan_collection(Collection(), value, ignored=[(4, 1)])
        pairs = {(m['left_note_id'], m['right_note_id']) for m in result['matches']}
        self.assertNotIn((1, 3), pairs)
        self.assertNotIn((1, 4), pairs)
        self.assertIn((2, 3), pairs)
        self.assertNotIn('ignored_pairs', result['config'])

    def test_live_index_respects_combined_permanent_and_session_ignores_without_rebuilding_snapshot(self):
        col = Collection()
        value, index = config('against'), live_service.LiveIndex()
        persisted = [[3, 5]]
        state = IgnoreState(load_permanent=lambda: list(persisted))
        index.scan(col, value, 1, ignored=state.effective_pairs())
        original = col.get_note
        reads = []
        col.get_note = lambda nid: (reads.append(nid), original(nid))[1]
        col.notes[5] = Note(5, {'Expression': 'same', 'ExpressionReading': 'a'}, 'Kiku', 1)
        state.ignore_session([(4, 5)])
        result = index.scan(col, value, 5, ignored=state.effective_pairs())
        self.assertEqual(result['matches'], [])
        self.assertNotIn('ignored_pairs', result['config'])
        # Changing ignored pairs (explicit or legacy config key) must not rebuild the full snapshot.
        self.assertNotIn(2, reads)
        reads.clear()
        legacy = dict(value, ignored_pairs=[[3, 5]])
        legacy_result = index.scan(col, legacy, 5)
        self.assertEqual({(m['left_note_id'], m['right_note_id']) for m in legacy_result['matches']}, {(4, 5)})
        self.assertNotIn('ignored_pairs', legacy_result['config'])
        self.assertNotIn(2, reads)

    def test_live_new_note_in_source_b_still_finds_source_a(self):
        col = Collection()
        value, index = config('against'), live_service.LiveIndex()
        index.scan(col, value, 1)
        col.notes[5] = Note(5, {'Word': 'same', 'WordReading': 'a'}, 'Kaishi', 2)
        result = index.scan(col, value, 5)
        pairs = {(m['left_note_id'], m['right_note_id']) for m in result['matches']}
        self.assertEqual(pairs, {(1, 5), (2, 5)})

    def test_selected_against_cross_restricts_source_a_to_selected_notes(self):
        col = Collection()
        reads = []
        original = col.get_note
        col.get_note = lambda nid: (reads.append(nid), original(nid))[1]
        preview = service.scan_collection(col, config('against', 'cross'), [1], preview=True)
        self.assertEqual(preview['counts'], [1, 2])
        self.assertEqual(preview['statistics'][0]['notes'], 1)
        self.assertEqual(preview['statistics'][1]['notes'], 2)
        self.assertEqual(preview['note_count'], 3)
        self.assertNotIn(2, reads)
        reads.clear()
        result = service.scan_collection(col, config('against', 'cross'), [1])
        self.assertEqual(result['note_count'], 3)
        self.assertEqual(result['overlap'][0]['notes'], 1)
        self.assertEqual(result['overlap'][0]['matched'], 1)
        self.assertEqual(result['overlap'][0]['percent'], 100.0)
        self.assertEqual(result['overlap'][1]['notes'], 2)
        self.assertNotIn(2, reads)
        pairs = {(m['left_note_id'], m['right_note_id']) for m in result['matches']}
        self.assertEqual(pairs, {(1, 3), (1, 4)})

    def test_selected_against_cross_same_note_type_restricts_only_source_a(self):
        col = Collection()
        value = config('against', 'cross')
        value['sources'][1] = dict(value['sources'][0])
        preview = service.scan_collection(col, value, [1], preview=True)
        self.assertEqual(preview['counts'], [1, 2])
        result = service.scan_collection(col, value, [1])
        self.assertEqual([(m['left_note_id'], m['right_note_id']) for m in result['matches']], [(1, 2)])
        self.assertEqual(result['overlap'][0]['notes'], 1)
        self.assertEqual(result['overlap'][1]['notes'], 2)


class SnapshotPruningTests(unittest.TestCase):
    def test_prune_two_note_group_resolves_group_and_updates_overlap(self):
        result = service.scan_collection(Collection(), config('within'), [1, 3])
        original_matches = list(result['matches'])
        pruned = prune_deleted_notes(result, [3])
        self.assertEqual(pruned['matches'], [])
        self.assertEqual(group_matches(pruned['matches']), [])
        self.assertNotIn(3, pruned['metadata'])
        self.assertIn(1, pruned['metadata'])
        self.assertEqual(pruned['overlap'][0]['matched'], 0)
        self.assertEqual(pruned['overlap'][0]['percent'], 0.0)
        self.assertEqual(pruned['overlap'][1]['matched'], 0)
        # Input result is not mutated.
        self.assertEqual(result['matches'], original_matches)
        self.assertIn(3, result['metadata'])

    def test_prune_three_plus_group_keeps_remaining_matches_and_statuses(self):
        result = service.scan_collection(Collection(), config(mode='all'))
        # Note 2 has reading 'b' (reading-mismatch); deleting 2 leaves 1, 3, 4 with exact matches only.
        pruned = prune_deleted_notes(result, [2])
        groups = group_matches(pruned['matches'])
        self.assertEqual(len(groups), 1)
        self.assertEqual(set(groups[0]['notes']), {1, 3, 4})
        self.assertEqual(groups[0]['statuses'], {'match'})
        self.assertNotIn(2, pruned['metadata'])
        self.assertEqual(pruned['overlap'][0]['matched'], 1)
        self.assertEqual(pruned['overlap'][1]['matched'], 2)

    def test_prune_cross_source_pivot_resolves_group_even_with_two_other_notes(self):
        # Cross mode: note 1 (Source A) vs notes 3, 4 (Source B). Deleting 1 removes all cross matches.
        col = Collection()
        del col.notes[2]
        result = service.scan_collection(col, config(mode='cross'))
        self.assertEqual(len(result['matches']), 2)
        pruned = prune_deleted_notes(result, [1])
        self.assertEqual(pruned['matches'], [])
        self.assertEqual(group_matches(pruned['matches']), [])

    def _multi_group_scan(self):
        col = Collection()
        col.notes = {
            1: Note(1, {'Expression': 'alpha', 'ExpressionReading': 'beta'}, 'Kiku', 1),
            2: Note(2, {'Expression': 'alpha', 'ExpressionReading': 'other'}, 'Kiku', 1),
            3: Note(3, {'Expression': 'gamma', 'ExpressionReading': 'beta'}, 'Kiku', 1),
            4: Note(4, {'Expression': 'gamma', 'ExpressionReading': 'beta'}, 'Kiku', 1),
        }
        cfg = {'operation': 'collection', 'mode': 'all', 'sources': [
            {'model': 'Kiku', 'field': 'Expression', 'deck': None},
            {'model': 'Kiku', 'field': 'ExpressionReading', 'deck': None},
        ]}
        return service.scan_collection(col, cfg)

    def test_prune_note_in_multiple_groups_updates_every_affected_group(self):
        result = self._multi_group_scan()
        groups_before = {g['value']: set(g['notes']) for g in group_matches(result['matches'])}
        self.assertEqual(groups_before, {'alpha': {1, 2}, 'beta': {1, 3, 4}, 'gamma': {3, 4}})
        pruned = prune_deleted_notes(result, [1])
        groups_after = {g['value']: set(g['notes']) for g in group_matches(pruned['matches'])}
        # 'alpha' resolves; 'beta' shrinks to {3, 4}; 'gamma' stays {3, 4}.
        self.assertEqual(groups_after, {'beta': {3, 4}, 'gamma': {3, 4}})

    def test_groups_losing_all_notes_counts_only_fully_deleted_groups(self):
        groups = group_matches(self._multi_group_scan()['matches'])
        # Groups: alpha={1, 2}, beta={1, 3, 4}, gamma={3, 4}
        self.assertEqual(groups_losing_all_notes(groups, [1]), 0)
        self.assertEqual(groups_losing_all_notes(groups, [1, 2]), 1)  # alpha only
        self.assertEqual(groups_losing_all_notes(groups, [3, 4]), 1)  # gamma only (beta keeps 1)
        self.assertEqual(groups_losing_all_notes(groups, [1, 3, 4]), 2)  # beta and gamma
        self.assertEqual(groups_losing_all_notes(groups, [1, 2, 3, 4]), 3)  # all three


if __name__ == '__main__': unittest.main()
