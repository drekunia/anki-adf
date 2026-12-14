import os, sys, types, copy, importlib.util
from pathlib import Path
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
anki_roots = [Path(r'C:\Program Files\Anki'), Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Anki']
qt_bin = next(root / 'app_packages' / 'PyQt6' / 'Qt6' / 'bin' for root in anki_roots if (root / 'app_packages' / 'PyQt6' / 'Qt6' / 'bin').is_dir())
qt_dll = os.add_dll_directory(str(qt_bin))
from PyQt6 import QtWidgets, QtGui, QtCore
app = QtWidgets.QApplication([])
QtGui.QFontDatabase.addApplicationFont(r'C:\Windows\Fonts\segoeui.ttf')
app.setFont(QtGui.QFont('Segoe UI', 9))
root = Path.cwd()
sys.path.insert(0, str(root))
import test_scanning as fixture
col = fixture.Collection()
decks_map = {1: 'A', 2: 'B', 3: 'Duplicates', 4: 'Cram'}
filtered_decks = {4}
cards_by_id = {}
for note in col.notes.values():
    note.tags = ['duplicate'] if note.id == 1 else []
    note._cards = [types.SimpleNamespace(id=note.id * 10 + 1, did=note.did, odid=0)]
    if note.id == 1:
        note._cards.append(types.SimpleNamespace(id=note.id * 10 + 2, did=2, odid=0))
    for card in note._cards:
        cards_by_id[card.id] = card
    note.cards = lambda n=note: list(n._cards)
col.models = types.SimpleNamespace(all=lambda: [
    {'name': 'Kiku', 'flds': [{'name': 'Expression'}, {'name': 'ExpressionReading'}]},
    {'name': 'Kaishi', 'flds': [{'name': 'Word'}, {'name': 'WordReading'}]}])
def _all_names_and_ids(skip_empty_default=False, include_filtered=True):
    return [types.SimpleNamespace(id=did, name=name) for did, name in decks_map.items() if include_filtered or did not in filtered_decks]
def _id_for_name(name):
    return next((did for did, existing in decks_map.items() if existing.casefold() == name.casefold()), None)
def _is_filtered(did):
    if isinstance(did, str): did = _id_for_name(did)
    return did in filtered_decks
def _deck_id(name, create=True):
    existing = _id_for_name(name)
    if existing is not None: return existing
    if not create: return None
    did = max(decks_map) + 1
    decks_map[did] = name
    return did
col.decks = types.SimpleNamespace(
    name=lambda did: decks_map[did],
    all_names_and_ids=_all_names_and_ids,
    id_for_name=_id_for_name,
    is_filtered=_is_filtered,
    id=_deck_id,
)
col.set_deck = lambda cids, did: [setattr(cards_by_id[cid], 'did', did) or setattr(cards_by_id[cid], 'odid', 0) for cid in cids]
col.add_custom_undo_entry = lambda label: 1
col.merge_undo_entries = lambda target: types.SimpleNamespace(card=True, deck=True)
col.tags = types.SimpleNamespace(bulk_add=lambda ids, tag: [col.notes[nid].tags.append(tag) for nid in ids if tag not in col.notes[nid].tags])
configuration = {'last': fixture.config(), 'presets': {'Demo': fixture.config()}, 'default_preset': 'Demo'}
mw = QtWidgets.QMainWindow()
mw.col = col
mw.pm = types.SimpleNamespace(name='QA')
mw.addonManager = types.SimpleNamespace(getConfig=lambda _: copy.deepcopy(configuration),
    writeConfig=lambda _, data: (configuration.clear(), configuration.update(copy.deepcopy(data))))
mw.form = types.SimpleNamespace(menuTools=QtWidgets.QMenu(mw))
mw.garbage_collect_on_dialog_finish = lambda _: None
browser = QtWidgets.QMainWindow()
browser.editor = None
browser.selected_notes = lambda: [1, 3]
browser.searches = []
browser.search_for = browser.searches.append
messages = []
aqt = types.ModuleType('aqt')
aqt.__path__ = []
aqt.mw = mw
aqt.dialogs = types.SimpleNamespace(open=lambda name, _: browser)
aqt.gui_hooks = types.SimpleNamespace(profile_will_close=[], browser_menus_did_init=[], add_cards_did_add_note=[], operation_did_execute=[])
qt = types.ModuleType('aqt.qt')
for module in (QtWidgets, QtGui, QtCore):
    for name in dir(module): setattr(qt, name, getattr(module, name))
utils = types.ModuleType('aqt.utils')
utils.qconnect = lambda signal, callback: signal.connect(callback)
utils.askUser = lambda *args, **kwargs: True
utils.showInfo = lambda *args, **kwargs: messages.append(args)
utils.showWarning = lambda *args, **kwargs: messages.append(args)
utils.tooltip = lambda *args, **kwargs: None
class QueryOp:
    def __init__(self, parent=None, op=None, success=None): self.op, self.callback, self.error = op, success, None
    def success(self, callback): self.callback=callback; return self
    def failure(self, callback): self.error=callback; return self
    def run_in_background(self):
        try: result = self.op(col)
        except Exception as exc:
            if self.error: self.error(exc)
            else: raise
        else:
            if self.callback: self.callback(result)
operations = types.ModuleType('aqt.operations')
operations.QueryOp = QueryOp
operations.CollectionOp = QueryOp
sys.modules.update({'aqt': aqt, 'aqt.qt': qt, 'aqt.utils': utils, 'aqt.operations': operations})
spec = importlib.util.spec_from_file_location('adfqa', root / '__init__.py', submodule_search_locations=[str(root)])
addon = importlib.util.module_from_spec(spec)
sys.modules['adfqa'] = addon
spec.loader.exec_module(addon)
# Untouched all-combinations defaults use one row; saved or added rows survive.
fresh = addon.CheckerDialog(browser, initial_config={})
assert fresh.mode.currentData() == 'all'
assert len(fresh.active_rows()) == 1
fresh.mode.setCurrentIndex(fresh.mode.findData('cross'))
assert len(fresh.active_rows()) == 2
fresh.mode.setCurrentIndex(fresh.mode.findData('all'))
assert len(fresh.active_rows()) == 1
fresh.add_source()
assert len(fresh.active_rows()) == 2
fresh.restore({'mode': 'all'})
assert len(fresh.active_rows()) == 1
fresh.restore(fixture.config(mode='all'))
assert len(fresh.active_rows()) == 2
fresh.mode.setCurrentIndex(fresh.mode.findData('cross'))
fresh.mode.setCurrentIndex(fresh.mode.findData('all'))
assert len(fresh.active_rows()) == 2
fresh.close()
checker = addon.CheckerDialog(browser)
assert checker.find.isEnabled(), checker.ready.text()
assert checker.preset_state.text() == 'Default', checker.preset_state.text()
assert not checker.preset_actions['delete'].isEnabled() is False
checker.preview()
assert 'unique values' in checker.rows[0].detail.text()
assert checker.rows[0].field.findText('Word') < 0
checker.rows[0].field.setEditText('ExpressionReading')
assert checker.preset_state.text() == 'Modified'
checker.save_current_preset()
assert checker.preset_state.text() != 'Modified'
checker.restore(fixture.config())
checker.operation.setCurrentIndex(checker.operation.findData('decks'))
assert not checker.find.isEnabled()
checker.scope_decks.item(0).setCheckState(QtCore.Qt.CheckState.Checked)
assert checker.find.isEnabled()
checker.mode.setCurrentIndex(1)
checker.add_source({'model': 'Kaishi', 'field': 'Word'})
assert len(checker.active_rows()) == 3
checker.remove_source(checker.rows[-1])
checker.restore(fixture.config())
checker.show()
app.processEvents()
checker.preview_timer.stop()
checker.preview()
checker.grab().save(str(root / '.qa' / 'main.png'))
result = addon.scan_collection(col, fixture.config(mode='all'))
from adfqa.results_ui import ResultsDialog
hooks_before = len(aqt.gui_hooks.operation_did_execute)
results = ResultsDialog(copy.deepcopy(result), browser)
results.show()
app.processEvents()
assert results.parentWidget() is browser
assert results.tree.columnCount() == 5 and results.notes.columnCount() == 7
assert len(results.note_views) == 2 and 'Expression' in results.note_views[0].toPlainText() or 'Word' in results.note_views[0].toPlainText()
assert results.tag.text() == ''
assert results.tag.placeholderText() == 'duplicate'
assert results.effective_tag() == 'duplicate'
results.tag.setText('custom')
assert results.effective_tag() == 'custom'
results.tag.clear()
results.set_checks(True)
assert results.tag_button.isEnabled()
assert results.targets() == {1, 3, 4}, results.targets()
assert '1 already tagged' in results.checked_label.text()
assert results.note_choices[0].currentText().split(' · ')[0] != results.note_choices[1].currentText().split(' · ')[0]
results.tags.setCurrentIndex(2)
assert results.targets() == {3, 4}
results.tags.setCurrentIndex(1)
assert results.targets() == {1}
results.tags.setCurrentIndex(0)
results.types.setCurrentIndex(2)
assert results.targets() == {3, 4}
results.types.setCurrentIndex(0)
assert not results.review_options['missing-reading'].isEnabled()
results.side.setCurrentIndex(1)
assert results.targets() == {1}
results.side.setCurrentIndex(2)
assert results.targets() == {3, 4}
results.side.setCurrentIndex(0)
first_note = results.notes.topLevelItem(0)
first_note.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
assert results.items[0].checkState(0) == QtCore.Qt.CheckState.PartiallyChecked
results.set_checks(True)
results.minimum.setValue(5)
assert not results.targets()
results.minimum.setValue(2)
results.group_clicked(results.items[0], 0)
assert browser.searches[-1] == 'nid:1,2,3,4'
results.grab().save(str(root / '.qa' / 'results.png'))
import adfqa.results_ui as result_module
notices = []
result_module.tooltip = lambda *args, **kwargs: notices.append(kwargs)
export_path = root / '.qa' / 'export-smoke.csv'
result_module.QFileDialog.getSaveFileName = lambda *args: (str(export_path), 'CSV files (*.csv)')
results.export()
assert export_path.exists()
assert results.export_status.isVisible()
assert not notices, 'CSV export must use inline feedback instead of a tooltip'
export_path.unlink()
results.tag_notes()
assert 'duplicate' in col.notes[3].tags
assert notices[-1]['parent'] is results
# Ticket #7: Bulk move to an existing normal deck from Results.
assert results.deck.currentText() == ''
deck_items = [results.deck.itemText(i) for i in range(results.deck.count())]
assert deck_items == ['A', 'B', 'Duplicates'], deck_items
assert 'Cram' not in deck_items
assert not results.move_button.isEnabled()
assert results.move_button.text() == 'Move 3 notes', results.move_button.text()
results.tags.setCurrentIndex(2)
assert results.move_button.text() == 'Move 0 notes', results.move_button.text()
results.tags.setCurrentIndex(0)
assert results.move_button.text() == 'Move 3 notes', results.move_button.text()
prompts = []
orig_ask = result_module.askUser
result_module.askUser = lambda text, **kwargs: (prompts.append(text), True)[1]
results.deck.setEditText('Duplicates')
assert results.move_button.isEnabled()
results.move_notes()
result_module.askUser = orig_ask
assert prompts and '4 cards' in prompts[-1] and '3 notes' in prompts[-1] and 'Undo' in prompts[-1], prompts
assert all(c.did == 3 for nid in (1, 3, 4) for c in col.notes[nid].cards())
assert results.result['metadata'][1]['decks'] == ['Duplicates']
assert results.result['metadata'][3]['decks'] == ['Duplicates']
assert results.result['metadata'][4]['decks'] == ['Duplicates']
# Current group's Notes table Decks column and comparison pane updated in place, checkboxes kept.
note_decks = {results.notes.topLevelItem(i).data(0, result_module.ROLE): results.notes.topLevelItem(i).text(2)
              for i in range(results.notes.topLevelItemCount())}
assert note_decks[1] == 'Duplicates' and note_decks[3] == 'Duplicates', note_decks
assert 'Decks: Duplicates' in results.note_views[0].toPlainText()
assert results.checked[0] == {1, 2, 3, 4}
assert notices[-1]['parent'] is results
# Active deck search filter reflects moved decks.
results.search.setText('Duplicates')
assert not results.items[0].isHidden()
results.search.setText('B')
assert results.items[0].isHidden()
results.search.clear()
# Ticket #8: Invalid/filtered deck warnings, new subdeck creation, and live deck-list sync.
warnings = []
orig_warn = result_module.showWarning
result_module.showWarning = lambda text, **kwargs: warnings.append(text)
results.deck.setEditText('Archive::')
assert results.move_button.isEnabled()
results.move_notes()
assert warnings and 'valid deck path' in warnings[-1].casefold(), warnings
results.deck.setEditText('Cram')
assert results.move_button.isEnabled()
results.move_notes()
assert 'filtered deck' in warnings[-1].casefold(), warnings
result_module.showWarning = orig_warn
prompts.clear()
orig_ask = result_module.askUser
result_module.askUser = lambda text, **kwargs: (prompts.append(text), True)[1]
results.deck.setEditText('Archive::Duplicates')
results.move_notes()
result_module.askUser = orig_ask
assert prompts and 'will be created' in prompts[-1].casefold(), prompts
deck_items = [results.deck.itemText(i) for i in range(results.deck.count())]
assert 'Archive::Duplicates' in deck_items and 'Cram' not in deck_items, deck_items
assert results.deck.currentText() == 'Archive::Duplicates'
# External deck changes refresh open Results dropdowns while preserving typed text.
decks_map[50] = 'ExternalDeck'
results.deck.setEditText('TypingInProgress')
for hook in list(aqt.gui_hooks.operation_did_execute):
    hook(types.SimpleNamespace(note=False, card=False, deck=True, notetype=False), None)
deck_items = [results.deck.itemText(i) for i in range(results.deck.count())]
assert 'ExternalDeck' in deck_items and results.deck.currentText() == 'TypingInProgress', (deck_items, results.deck.currentText())
# Ticket #9: No-op moves, partial already-in-deck, Filtered Deck cards, and deleted notes.
infos = []
orig_info = result_module.showInfo
result_module.showInfo = lambda text, **kwargs: infos.append(text)
prompts.clear()
orig_ask = result_module.askUser
result_module.askUser = lambda text, **kwargs: (prompts.append(text), True)[1]
results.deck.setEditText('Archive::Duplicates')
results.move_notes()
assert not prompts and infos and 'already in' in infos[-1].casefold(), (prompts, infos)
# Simulate one card in a Filtered Deck, one deleted note, and two cards already in destination.
archive_did = col.decks.id_for_name('Archive::Duplicates')
col.notes[3]._cards[0].did = 4
col.notes[3]._cards[0].odid = archive_did
deleted_note = col.notes.pop(4)
infos.clear()
results.move_notes()
assert prompts, 'Expected confirmation when one card needs pulling from Filtered Deck'
assert '1 card' in prompts[-1] and '2 cards already in' in prompts[-1].casefold() and 'filtered deck' in prompts[-1].casefold() and '1 note' in prompts[-1].casefold(), prompts[-1]
assert col.notes[3]._cards[0].did == archive_did and col.notes[3]._cards[0].odid == 0
# All targeted notes deleted -> informational notice, no confirmation.
prompts.clear()
infos.clear()
results.set_checks(False)
results.checked[0] = {4}
results.sync_checks()
results.move_notes()
assert not prompts and infos and 'no longer exist' in infos[-1].casefold(), (prompts, infos)
col.notes[4] = deleted_note
results.set_checks(True)
result_module.showInfo = orig_info
result_module.askUser = orig_ask
# Search again closes old results before opening settings, including when canceled.
real_checker = addon.CheckerDialog
captured = []
addon.CheckerDialog = lambda owner, initial_config=None: types.SimpleNamespace(
    exec=lambda: (captured.append((owner, initial_config)), 0)[1])
old_result = results.result
results.search_again()
assert results.result is old_result and not results.isVisible()
assert captured[-1] == (browser, old_result['config'])
addon.CheckerDialog = lambda owner, initial_config=None: types.SimpleNamespace(
    exec=lambda: 1, config=lambda: fixture.config('within'), selected_ids=lambda: [1, 3])
previous_window = results
previous_window.show()
results.search_again()
assert not previous_window.isVisible()
results = next(dialog for dialog in result_module._open_results if dialog.isVisible())
assert results is not previous_window and results.result is not old_result
assert set(results.groups[0]['notes']) == {1, 3}
assert not results.targets() and results.parentWidget() is browser
assert results.side.count() == 3 and not results.export_status.isVisible()
assert configuration['profiles']['QA']['history'][0]['config']['operation'] == 'within'
addon.CheckerDialog = real_checker
# Empty scans clear old notes, choices and detail panes without replacing the window.
scanned = results.result
empty = dict(scanned, matches=[], metadata={})
results.replace_result(empty)
assert not results.groups and results.notes.topLevelItemCount() == 0
assert all(choice.count() == 0 for choice in results.note_choices)
assert results.deck.currentText() == ''
results.replace_result(scanned)
results.set_checks(True)
results.ignore_selected()
assert not results.groups
assert configuration['profiles']['QA']['ignored_pairs']
assert not messages, messages
results.close()
assert len(aqt.gui_hooks.operation_did_execute) == hooks_before
checker.close()
opened = []
addon.CheckerDialog = lambda owner, initial_config=None: types.SimpleNamespace(exec=lambda: (opened.append(owner), 0)[1])
addon.open_duplicate_checker()
assert opened == [browser]
changes = types.SimpleNamespace(note=True, card=True, deck=False, notetype=False)
addon._expected_add_change = True
previous_generation = addon._live_index.generation
addon._invalidate_live(changes, None)
assert addon._live_index.generation == previous_generation
addon._invalidate_live(changes, None)
assert addon._live_index.generation == previous_generation + 1
print('PASS: real Qt configuration, previews, preset updates, scope validation, source filtering, split details, tri-state checks, tagging counts/targets, Browser navigation, and ignore list', flush=True)
