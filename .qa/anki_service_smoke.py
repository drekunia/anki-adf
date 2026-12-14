import sys, types, importlib.util
from pathlib import Path
root = Path.cwd()
package = types.ModuleType('adfserviceqa')
package.__path__ = [str(root)]
sys.modules['adfserviceqa'] = package
from adfserviceqa.scan_service import scan_collection
from adfserviceqa.live_index import LiveIndex
from adfserviceqa.deck_move import normal_decks, plan_deck_move, execute_deck_move
from anki.collection import Collection
import tempfile
folder = tempfile.mkdtemp(prefix='collection-', dir=str(root / '.qa'))
col = Collection(str(Path(folder) / 'collection.anki2'))
try:
    decks = [col.decks.id('QA Mining'), col.decks.id('QA Kaishi')]
    def make_model(name, fields, siblings=1):
        model = col.models.new(name)
        for name in fields: col.models.add_field(model, col.models.new_field(name))
        for i in range(siblings):
            template = col.models.new_template('Card ' + str(i+1))
            template['qfmt'] = str(i+1) + ' {{' + fields[0] + '}}'
            template['afmt'] = '{{FrontSide}}'
            col.models.add_template(model, template)
        col.models.add(model)
        return model
    kiku = make_model('QA Kiku', ['Expression', 'ExpressionReading', 'Meaning'], 2)
    kaishi = make_model('QA Kaishi', ['Word', 'WordReading', 'Definition'])
    def add(model, did, value, reading):
        note = col.new_note(model)
        note[model['flds'][0]['name']] = value
        note[model['flds'][1]['name']] = reading
        col.add_note(note, did)
        return note
    a = add(kiku, decks[0], 'same', 'a')
    b = add(kaishi, decks[1], '<b>same</b>', 'a')
    value = {'operation':'collection', 'mode':'cross', 'sources':[
        {'model':'QA Kiku', 'deck':None, 'field':'Expression'},
        {'model':'QA Kaishi', 'deck':None, 'field':'Word'}]}
    result = scan_collection(col, value)
    assert len(result['matches']) == 1 and result['matches'][0]['status'] == 'normalized-match'
    assert result['metadata'][int(a.id)]['fields']['Expression'] == 'same'
    value.update(operation='decks', decks=['QA Mining', 'QA Kaishi'])
    assert len(scan_collection(col, value)['matches']) == 1
    # Any suspended sibling excludes the entire note, even if another is active.
    sibling = a.cards()[0]
    sibling.queue = -1
    sibling.did = decks[1]
    col.update_card(sibling)
    value['exclude_suspended'] = True
    assert scan_collection(col, value)['matches'] == []
    value['exclude_suspended'] = False
    result = scan_collection(col, value)
    assert result['metadata'][int(a.id)]['decks'] == ['QA Kaishi', 'QA Mining']
    col.tags.bulk_add([a.id, b.id], 'qa_duplicate qa::nested')
    assert 'qa_duplicate' in col.get_note(a.id).tags
    assert 'qa::nested' in col.get_note(a.id).tags
    assert {'qa_duplicate', 'qa::nested'}.issubset(set(col.tags.all()))
    assert col.undo_status().undo
    col.undo()
    assert 'qa_duplicate' not in col.get_note(a.id).tags
    assert 'qa::nested' not in col.get_note(a.id).tags
    value['operation'] = 'against'
    index = LiveIndex()
    index.scan(col, value, int(a.id))
    new = add(kiku, decks[0], 'same', 'a')
    result = index.scan(col, value, int(new.id))
    assert len(result['matches']) == 1
    value['ignored_pairs'] = [[int(new.id), int(b.id)]]
    assert index.scan(col, value, int(new.id))['matches'] == []
    # Undoable multi-card note deletion removes all cards, updates live index, and restores them on Undo.
    del value['ignored_pairs']
    cards_before = len(a.cards())
    assert cards_before == 2
    def matched_peers(seed_id):
        return {nid for m in index.scan(col, value, seed_id)['matches']
                for nid in (m['left_note_id'], m['right_note_id']) if nid != seed_id}
    assert matched_peers(int(b.id)) == {int(a.id), int(new.id)}
    col.remove_notes([a.id])
    assert col.find_notes(f'nid:{a.id}') == []
    assert col.undo_status().undo
    index.invalidate()
    assert matched_peers(int(b.id)) == {int(new.id)}
    col.undo()
    assert len(col.get_note(a.id).cards()) == cards_before
    index.invalidate()
    assert matched_peers(int(b.id)) == {int(a.id), int(new.id)}
    dest_did = col.decks.id('QA Duplicates')
    assert 'QA Duplicates' in normal_decks(col)
    # Partial already-in-deck: Note a has one card in QA Kaishi and one in QA Mining.
    partial_plan = plan_deck_move(col, [int(a.id)], 'QA Kaishi')
    assert partial_plan.status == 'ready' and len(partial_plan.card_ids) == 1 and partial_plan.already_in_deck_cards == 1
    plan = plan_deck_move(col, [int(a.id)], 'QA Duplicates')
    assert plan.status == 'ready' and len(plan.card_ids) == 2 and plan.moving_note_ids == [int(a.id)]
    execute_deck_move(col, plan)
    assert sorted(col.decks.name(c.did) for c in col.get_note(a.id).cards()) == ['QA Duplicates', 'QA Duplicates']
    col.undo()
    assert sorted(col.decks.name(c.did) for c in col.get_note(a.id).cards()) == ['QA Kaishi', 'QA Mining']
    filtered_did = col.decks.new_filtered('QA Filtered')
    assert 'QA Filtered' not in normal_decks(col)
    assert plan_deck_move(col, [int(a.id)], 'QA Filtered').status == 'invalid'
    assert plan_deck_move(col, [int(a.id)], 'QA Filtered::Sub').status == 'invalid'
    assert plan_deck_move(col, [int(a.id)], 'QA Archive::').status == 'invalid'
    nested_plan = plan_deck_move(col, [int(a.id)], 'QA Archive::Duplicates')
    assert nested_plan.status == 'ready' and nested_plan.creates_deck is True
    execute_deck_move(col, nested_plan)
    assert sorted(col.decks.name(c.did) for c in col.get_note(a.id).cards()) == ['QA Archive::Duplicates', 'QA Archive::Duplicates']
    col.undo()
    assert sorted(col.decks.name(c.did) for c in col.get_note(a.id).cards()) == ['QA Kaishi', 'QA Mining']
    assert col.decks.id_for_name('QA Archive::Duplicates') is None
    # Pull cards out of a real Filtered Deck, skip deleted notes, and detect no-op moves.
    col.sched.rebuild_filtered_deck(filtered_did)
    b_card_before = col.get_note(b.id).cards()[0]
    assert b_card_before.did == filtered_did and b_card_before.odid == decks[1]
    drift_plan = plan_deck_move(col, [int(b.id), 999999999], 'QA Duplicates')
    assert drift_plan.status == 'ready' and drift_plan.filtered_deck_cards == 1 and drift_plan.skipped_deleted_notes == 1
    execute_deck_move(col, drift_plan)
    b_card_after = col.get_note(b.id).cards()[0]
    assert b_card_after.did == dest_did and b_card_after.odid == 0
    assert plan_deck_move(col, [int(b.id)], 'QA Duplicates').status == 'noop'
    assert plan_deck_move(col, [999999999], 'QA Duplicates').status == 'no_notes'
    col.undo()
    b_card_undone = col.get_note(b.id).cards()[0]
    assert b_card_undone.did == filtered_did and b_card_undone.odid == decks[1]
    print('PASS: real Anki temporary collection — deck/source search, normalized matching, multiple decks, any-sibling suspension, undoable tags, undoable note deletion, undoable deck moves, incremental mining index and ignore pairs', flush=True)
finally:
    col.close()
