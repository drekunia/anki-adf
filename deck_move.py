"""Collection-level planning and execution for moving cards of targeted notes to a deck."""
from dataclasses import dataclass, field

try:
    from anki.errors import NotFoundError
except ImportError:
    class NotFoundError(LookupError):
        pass


@dataclass
class DeckMovePlan:
    status: str
    deck_name: str = ''
    deck_id: int | None = None
    creates_deck: bool = False
    card_ids: list[int] = field(default_factory=list)
    moving_note_ids: list[int] = field(default_factory=list)
    already_in_deck_cards: int = 0
    filtered_deck_cards: int = 0
    skipped_deleted_notes: int = 0
    error: str | None = None


def normal_decks(col):
    """Return normal (non-filtered) deck names sorted case-insensitively."""
    entries = col.decks.all_names_and_ids(include_filtered=False)
    return sorted((entry.name for entry in entries), key=str.casefold)


def validate_deck_name(raw_deck_name):
    """Normalize and validate an Anki deck path using '::' hierarchy separators."""
    text = (raw_deck_name or '').strip()
    if not text:
        return None, 'Enter or choose a destination deck name.'
    parts = [part.strip() for part in text.split('::')]
    if any(not part for part in parts):
        return None, f"'{text}' is not a valid deck path. Remove leading, trailing, or empty '::' segments."
    return '::'.join(parts), None


def _filtered_collision(col, deck_name):
    parts = deck_name.split('::')
    for i in range(1, len(parts) + 1):
        prefix = '::'.join(parts[:i])
        did = col.decks.id_for_name(prefix)
        if did is not None and col.decks.is_filtered(did):
            canonical = col.decks.name(did)
            if i == len(parts):
                return f"'{canonical}' is a filtered deck. Cards cannot be moved into a filtered deck."
            return f"'{canonical}' is a filtered deck. A subdeck cannot be created under a filtered deck."
    return None


def plan_deck_move(col, note_ids, raw_deck_name):
    """Inspect live cards of targeted notes and plan a move to a normal deck."""
    name, error = validate_deck_name(raw_deck_name)
    if error:
        return DeckMovePlan(status='invalid', error=error)
    collision = _filtered_collision(col, name)
    if collision:
        return DeckMovePlan(status='invalid', error=collision)
    dest_did = col.decks.id_for_name(name)
    canonical = col.decks.name(dest_did) if dest_did is not None else name
    card_ids = []
    moving_note_ids = []
    already_in_deck_cards = 0
    filtered_deck_cards = 0
    existing_notes = 0
    skipped_deleted_notes = 0
    for nid in note_ids:
        try:
            note = col.get_note(nid)
        except (KeyError, NotFoundError):
            skipped_deleted_notes += 1
            continue
        existing_notes += 1
        note_move_cards = []
        for card in note.cards():
            in_filtered = bool(getattr(card, 'odid', 0))
            if dest_did is not None and card.did == dest_did and not in_filtered:
                already_in_deck_cards += 1
            else:
                note_move_cards.append(card.id)
                if in_filtered:
                    filtered_deck_cards += 1
        if note_move_cards:
            card_ids.extend(note_move_cards)
            moving_note_ids.append(nid)
    if existing_notes == 0:
        status = 'no_notes'
    elif not card_ids:
        status = 'noop'
    else:
        status = 'ready'
    return DeckMovePlan(
        status=status,
        deck_name=canonical,
        deck_id=dest_did,
        creates_deck=dest_did is None,
        card_ids=card_ids,
        moving_note_ids=moving_note_ids,
        already_in_deck_cards=already_in_deck_cards,
        filtered_deck_cards=filtered_deck_cards,
        skipped_deleted_notes=skipped_deleted_notes,
    )


def execute_deck_move(col, plan):
    """Move planned cards into the destination deck in a single Anki undo step."""
    if plan.status != 'ready' or not plan.card_ids:
        return None
    if plan.creates_deck:
        entry = col.add_custom_undo_entry(f"Move cards to {plan.deck_name}")
        dest_did = col.decks.id(plan.deck_name)
        plan.deck_id = dest_did
        plan.deck_name = col.decks.name(dest_did)
        col.set_deck(plan.card_ids, dest_did)
        return col.merge_undo_entries(entry)
    return col.set_deck(plan.card_ids, plan.deck_id)
