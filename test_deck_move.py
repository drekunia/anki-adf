"""Unit tests for the deck-move collection service without a running Anki installation."""
import types
import unittest
import deck_move


class FakeCard:
    def __init__(self, cid, did, odid=0):
        self.id = cid
        self.did = did
        self.odid = odid


class FakeNote:
    def __init__(self, nid, cards):
        self.id = nid
        self._cards = list(cards)

    def cards(self):
        return list(self._cards)


class FakeDeckManager:
    def __init__(self, decks=None, filtered=None):
        self._decks = dict(decks or {1: 'A', 2: 'B', 3: 'Duplicates'})
        self._filtered = set(filtered or ())
        self._next_id = max(self._decks, default=0) + 1

    def all_names_and_ids(self, skip_empty_default=False, include_filtered=True):
        items = []
        for did, name in self._decks.items():
            if not include_filtered and did in self._filtered:
                continue
            items.append(types.SimpleNamespace(id=did, name=name))
        return items

    def name(self, did):
        return self._decks[did]

    def id_for_name(self, name):
        folded = name.casefold()
        for did, existing in self._decks.items():
            if existing.casefold() == folded:
                return did
        return None

    def is_filtered(self, did):
        return did in self._filtered

    def id(self, name, create=True):
        existing = self.id_for_name(name)
        if existing is not None:
            return existing
        if not create:
            return None
        parts = name.split('::')
        if len(parts) > 1:
            parent_id = self.id_for_name('::'.join(parts[:-1]))
            if parent_id is not None:
                name = self._decks[parent_id] + '::' + parts[-1]
        did = self._next_id
        self._next_id += 1
        self._decks[did] = name
        return did


class FakeCollection:
    def __init__(self, notes=None, decks=None, filtered=None):
        self.decks = FakeDeckManager(decks, filtered)
        self.notes = dict(notes or {})
        self.cards = {card.id: card for note in self.notes.values() for card in note.cards()}
        self.set_deck_calls = []
        self.undo_entries = []
        self.merged_undo_targets = []

    def get_note(self, nid):
        if nid not in self.notes:
            raise KeyError(nid)
        return self.notes[nid]

    def add_custom_undo_entry(self, label):
        entry = len(self.undo_entries) + 1
        self.undo_entries.append(label)
        return entry

    def merge_undo_entries(self, target):
        self.merged_undo_targets.append(target)
        return types.SimpleNamespace(card=True, deck=True)

    def set_deck(self, card_ids, deck_id):
        if self.decks.is_filtered(deck_id):
            raise RuntimeError('Filtered deck cannot be a move destination')
        self.set_deck_calls.append((list(card_ids), deck_id))
        for cid in card_ids:
            card = self.cards[cid]
            card.did = deck_id
            card.odid = 0
        return types.SimpleNamespace(card=True, deck=False, count=len(card_ids))


class DeckMoveCoreTests(unittest.TestCase):
    def test_normal_decks_sorts_case_insensitively_and_excludes_filtered(self):
        col = FakeCollection(
            decks={1: 'zeta', 2: 'Alpha', 3: 'Filtered', 4: 'beta'},
            filtered={3},
        )
        self.assertEqual(deck_move.normal_decks(col), ['Alpha', 'beta', 'zeta'])

    def test_plan_and_execute_moves_all_sibling_cards_of_targeted_notes(self):
        col = FakeCollection(
            notes={
                10: FakeNote(10, [FakeCard(101, 1), FakeCard(102, 2)]),
                20: FakeNote(20, [FakeCard(201, 1)]),
            },
            decks={1: 'A', 2: 'B', 3: 'Duplicates'},
        )
        plan = deck_move.plan_deck_move(col, [10, 20], 'duplicates')
        self.assertEqual(plan.status, 'ready')
        self.assertEqual(plan.deck_name, 'Duplicates')
        self.assertFalse(plan.creates_deck)
        self.assertEqual(plan.card_ids, [101, 102, 201])
        self.assertEqual(plan.moving_note_ids, [10, 20])

        deck_move.execute_deck_move(col, plan)
        self.assertEqual(col.set_deck_calls, [([101, 102, 201], 3)])
        self.assertEqual([c.did for c in col.notes[10].cards()], [3, 3])
        self.assertEqual([c.did for c in col.notes[20].cards()], [3])

    def test_malformed_deck_paths_are_rejected(self):
        col = FakeCollection(notes={10: FakeNote(10, [FakeCard(101, 1)])})
        for bad in ('', '   ', '::Sub', 'Deck::', 'A::::B', 'A:: ::B'):
            plan = deck_move.plan_deck_move(col, [10], bad)
            self.assertEqual(plan.status, 'invalid', bad)
            self.assertTrue(plan.error, bad)
            self.assertIsNone(deck_move.execute_deck_move(col, plan))

    def test_filtered_deck_and_filtered_ancestor_are_rejected(self):
        col = FakeCollection(
            notes={10: FakeNote(10, [FakeCard(101, 1)])},
            decks={1: 'A', 4: 'Filtered'},
            filtered={4},
        )
        for bad in ('Filtered', 'filtered', 'Filtered::Sub'):
            plan = deck_move.plan_deck_move(col, [10], bad)
            self.assertEqual(plan.status, 'invalid', bad)
            self.assertIn('filtered deck', plan.error.casefold(), bad)

    def test_new_nested_subdeck_creates_deck_and_merges_single_undo_entry(self):
        col = FakeCollection(
            notes={10: FakeNote(10, [FakeCard(101, 1)])},
            decks={1: 'A', 2: 'Archive'},
        )
        plan = deck_move.plan_deck_move(col, [10], ' archive :: Duplicates ')
        self.assertEqual(plan.status, 'ready')
        self.assertEqual(plan.deck_name, 'archive::Duplicates')
        self.assertTrue(plan.creates_deck)
        self.assertIsNone(plan.deck_id)

        deck_move.execute_deck_move(col, plan)
        new_did = col.decks.id_for_name('Archive::Duplicates')
        self.assertIsNotNone(new_did)
        self.assertEqual(plan.deck_name, 'Archive::Duplicates')
        self.assertEqual(col.notes[10].cards()[0].did, new_did)
        self.assertEqual(len(col.undo_entries), 1)
        self.assertEqual(col.merged_undo_targets, [1])

    def test_skips_cards_already_in_destination_and_detects_full_noop(self):
        col = FakeCollection(
            notes={
                10: FakeNote(10, [FakeCard(101, 3), FakeCard(102, 1)]),
                20: FakeNote(20, [FakeCard(201, 3)]),
            },
            decks={1: 'A', 3: 'Duplicates'},
        )
        plan = deck_move.plan_deck_move(col, [10, 20], 'Duplicates')
        self.assertEqual(plan.status, 'ready')
        self.assertEqual(plan.card_ids, [102])
        self.assertEqual(plan.moving_note_ids, [10])
        self.assertEqual(plan.already_in_deck_cards, 2)

        deck_move.execute_deck_move(col, plan)
        self.assertEqual(col.set_deck_calls, [([102], 3)])

        noop = deck_move.plan_deck_move(col, [10, 20], 'Duplicates')
        self.assertEqual(noop.status, 'noop')
        self.assertEqual(noop.card_ids, [])
        self.assertEqual(noop.already_in_deck_cards, 3)

    def test_skips_deleted_notes_and_aborts_when_none_remain(self):
        col = FakeCollection(
            notes={10: FakeNote(10, [FakeCard(101, 1)])},
            decks={1: 'A', 3: 'Duplicates'},
        )
        partial = deck_move.plan_deck_move(col, [10, 999], 'Duplicates')
        self.assertEqual(partial.status, 'ready')
        self.assertEqual(partial.moving_note_ids, [10])
        self.assertEqual(partial.skipped_deleted_notes, 1)

        gone = deck_move.plan_deck_move(col, [999, 1000], 'Duplicates')
        self.assertEqual(gone.status, 'no_notes')
        self.assertEqual(gone.skipped_deleted_notes, 2)

    def test_pulls_cards_out_of_filtered_deck_even_when_home_deck_matches(self):
        col = FakeCollection(
            notes={
                10: FakeNote(10, [FakeCard(101, 4, odid=3), FakeCard(102, 4, odid=1)]),
            },
            decks={1: 'A', 3: 'Duplicates', 4: 'Filtered'},
            filtered={4},
        )
        plan = deck_move.plan_deck_move(col, [10], 'Duplicates')
        self.assertEqual(plan.status, 'ready')
        self.assertEqual(plan.card_ids, [101, 102])
        self.assertEqual(plan.already_in_deck_cards, 0)
        self.assertEqual(plan.filtered_deck_cards, 2)

        deck_move.execute_deck_move(col, plan)
        self.assertEqual([(c.did, c.odid) for c in col.notes[10].cards()], [(3, 0), (3, 0)])

    def test_status_enum_and_prompt_formatters(self):
        plan = deck_move.DeckMovePlan(
            status=deck_move.MovePlanStatus.READY,
            deck_name='Archive::Dupes',
            creates_deck=True,
            card_ids=[101],
            moving_note_ids=[10],
            already_in_deck_cards=1,
            filtered_deck_cards=1,
            skipped_deleted_notes=1,
        )
        self.assertIs(plan.status, deck_move.MovePlanStatus.READY)
        self.assertEqual(plan.status, 'ready')
        confirm = deck_move.format_move_confirmation(plan)
        self.assertIn("Move 1 card (from 1 note) to 'Archive::Dupes'?", confirm)
        self.assertIn("1 card already in 'Archive::Dupes' will be skipped.", confirm)
        self.assertIn('1 card will be removed from a filtered deck.', confirm)
        self.assertIn('1 targeted note no longer exists and will be skipped.', confirm)
        self.assertIn("Deck 'Archive::Dupes' does not exist yet and will be created.", confirm)

        noop = deck_move.DeckMovePlan(
            status=deck_move.MovePlanStatus.NOOP,
            deck_name='Duplicates',
            already_in_deck_cards=2,
            skipped_deleted_notes=2,
        )
        noop_text = deck_move.format_move_noop(noop)
        self.assertIn("All 2 cards of the targeted notes are already in 'Duplicates'.", noop_text)
        self.assertIn('2 targeted notes no longer exist and were skipped.', noop_text)


if __name__ == '__main__':
    unittest.main()
