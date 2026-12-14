import os, sys, types, copy, importlib.util
from pathlib import Path
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
anki_dir = next((Path(p) for p in (
    os.environ.get('ANKI_DIR'),
    r'C:\Program Files\Anki',
    Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Anki',
) if p and (Path(p) / 'app_packages' / 'PyQt6' / 'Qt6' / 'bin').is_dir()), Path(r'C:\Program Files\Anki'))
qt_dll = os.add_dll_directory(str(anki_dir / 'app_packages' / 'PyQt6' / 'Qt6' / 'bin'))
from PyQt6 import QtWidgets, QtGui, QtCore
app = QtWidgets.QApplication([])
QtGui.QFontDatabase.addApplicationFont(r'C:\Windows\Fonts\segoeui.ttf')
app.setFont(QtGui.QFont('Segoe UI', 9))
root = Path.cwd()
sys.path.insert(0, str(root))
import test_scanning as fixture
from test_deck_move import FakeDeckManager
col = fixture.Collection()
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
col.decks = FakeDeckManager({1: 'A', 2: 'B', 3: 'Duplicates', 4: 'Filtered'}, filtered={4})
col.set_deck = lambda cids, did: [setattr(cards_by_id[cid], 'did', did) or setattr(cards_by_id[cid], 'odid', 0) for cid in cids]
col.add_custom_undo_entry = lambda label: 1
col.merge_undo_entries = lambda target: types.SimpleNamespace(card=True, deck=True)
col.tags = types.SimpleNamespace(
    all=lambda: sorted({t for n in col.notes.values() for t in n.tags} | {'Review::JP', 'dup::kanji', 'my_tag_old'}),
    bulk_add=lambda ids, tag_str: [
        col.notes[nid].tags.append(t)
        for nid in ids
        for t in tag_str.split()
        if t.casefold() not in {existing.casefold() for existing in col.notes[nid].tags}
    ],
)
configuration = {'last': fixture.config(), 'presets': {'Demo': fixture.config()}, 'default_preset': 'Demo'}
config_writes = []
mw = QtWidgets.QMainWindow()
mw.col = col
mw.pm = types.SimpleNamespace(name='QA')
mw.addonManager = types.SimpleNamespace(getConfig=lambda _: copy.deepcopy(configuration),
    writeConfig=lambda _, data: (config_writes.append(copy.deepcopy(data)), configuration.clear(), configuration.update(copy.deepcopy(data))))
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
aqt.gui_hooks = types.SimpleNamespace(profile_will_close=[], browser_menus_did_init=[], add_cards_did_add_note=[], operation_did_execute=[], sync_did_finish=[])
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
checker.operation.setCurrentIndex(checker.operation.findData('against'))
assert checker.rows[0].title() == 'Source A (selected notes)', checker.rows[0].title()
assert checker.rows[1].title() == 'Source B (collection)', checker.rows[1].title()
assert 'Source A is restricted to selected notes' in checker.scope_hint.text(), checker.scope_hint.text()
checker.preview()
assert checker.rows[0].detail.text().startswith('1 matching notes'), checker.rows[0].detail.text()
assert checker.rows[1].detail.text().startswith('2 matching notes'), checker.rows[1].detail.text()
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
assert results.tag.line_edit.placeholderText() == 'duplicate'
assert results.tag.effective_tags() == ['duplicate']
assert results.tag.collection_tags() == ['dup::kanji', 'duplicate', 'my_tag_old', 'Review::JP']
# Per-token autocomplete via real Qt event pipeline on the completer popup (Down+Return, Tab, Space, unhighlighted Return).
results.tag.line_edit.setText('dup::kanji rev')
results.tag.line_edit.setCursorPosition(len('dup::kanji rev'))
results.tag.line_edit.textEdited.emit(results.tag.line_edit.text())
popup = results.tag.line_edit._completer.popup()
assert popup.isVisible()
assert results.tag.line_edit._completer.completionCount() == 1
assert results.tag.line_edit._completer.currentCompletion() == 'Review::JP'
QtWidgets.QApplication.sendEvent(popup, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Down, QtCore.Qt.KeyboardModifier.NoModifier))
QtWidgets.QApplication.sendEvent(popup, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.NoModifier))
assert results.tag.text() == 'dup::kanji Review::JP '
assert results.tag.effective_tags() == ['dup::kanji', 'Review::JP']
# Tab accepts the top completion through the popup event filter even without Down arrow.
results.tag.line_edit.setText('kanj')
results.tag.line_edit.setCursorPosition(4)
results.tag.line_edit.textEdited.emit('kanj')
assert popup.isVisible()
QtWidgets.QApplication.sendEvent(popup, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Tab, QtCore.Qt.KeyboardModifier.NoModifier))
assert results.tag.text() == 'dup::kanji '
# Typing a brand-new tag that is a prefix of a collection tag: unhighlighted Return or Space never overwrites it.
results.tag.line_edit.setText('my_tag')
results.tag.line_edit.setCursorPosition(len('my_tag'))
results.tag.line_edit.textEdited.emit('my_tag')
assert popup.isVisible()
QtWidgets.QApplication.sendEvent(popup, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.NoModifier))
assert not popup.isVisible()
assert results.tag.text() == 'my_tag'
assert results.isVisible()
results.tag.line_edit.textEdited.emit('my_tag')
assert popup.isVisible()
QtWidgets.QApplication.sendEvent(popup, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Space, QtCore.Qt.KeyboardModifier.NoModifier, ' '))
assert not popup.isVisible()
assert results.tag.text() == 'my_tag '
assert results.tag.effective_tags() == ['my_tag']
# Pressing Enter when popup is closed does not close dialog or trigger tagging.
QtWidgets.QApplication.sendEvent(results.tag.line_edit, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.NoModifier))
assert results.isVisible()
# Checkable popover: refreshes fresh tags on open, flips/clamps within screen geometry, syncs live both ways, supports inline Add and Clear.
col.notes[2].tags.append('opened_fresh_tag')
screen_rect = QtGui.QGuiApplication.primaryScreen().availableGeometry()
results.move(screen_rect.left(), max(screen_rect.top(), screen_rect.bottom() - results.height() + 1))
app.processEvents()
results.tag.open_popover()
popover = results.tag._popover
assert popover.isVisible()
assert 'opened_fresh_tag' in results.tag.collection_tags()
assert screen_rect.contains(popover.frameGeometry()), (popover.frameGeometry(), screen_rect)
assert popover.list_widget.item(0).text() == 'my_tag (new)'
assert popover.list_widget.item(0).checkState() == QtCore.Qt.CheckState.Checked
review_item = next(popover.list_widget.item(i) for i in range(popover.list_widget.count()) if popover.list_widget.item(i).data(popover.ROLE) == 'Review::JP')
review_item.setCheckState(QtCore.Qt.CheckState.Checked)
assert results.tag.effective_tags() == ['my_tag', 'Review::JP']
# Programmatic line-edit update refreshes open popover live.
results.tag.set_text('my_tag dup::kanji')
kanji_item = next(popover.list_widget.item(i) for i in range(popover.list_widget.count()) if popover.list_widget.item(i).data(popover.ROLE) == 'dup::kanji')
assert kanji_item.checkState() == QtCore.Qt.CheckState.Checked
popover.filter_edit.setText('brand_new_popover')
assert popover.add_button.isVisible()
assert screen_rect.contains(popover.frameGeometry()), (popover.frameGeometry(), screen_rect)
assert popover.clear_button.geometry().bottom() < popover.height()
popover.add_button.click()
assert 'brand_new_popover' in results.tag.effective_tags()
popover.clear_button.click()
assert results.tag.text() == ''
assert results.tag.effective_tags() == ['duplicate']
popover.hide()
col.notes[2].tags.remove('opened_fresh_tag')
results.refresh_collection_tags()
# Mid-typing malformed hierarchy holds prior tag-state filter steady (no flicker), disables Tag button, and shows inline hint.
results.set_checks(True)
results.tags.setCurrentIndex(1)  # Only already-tagged notes
results.tag.set_text('jp:')
assert results.items[0].isHidden()
results.tag.set_text('jp::')
assert not results.tag_button.isEnabled()
assert 'Invalid tag: "jp::"' in results.checked_label.text()
assert results.items[0].isHidden()
results.tag.clear()
results.tags.setCurrentIndex(0)
assert results.tag_button.isEnabled()
assert results.targets() == {1, 3, 4}, results.targets()
assert '1 already tagged' in results.checked_label.text()
# Multi-tag partition: note 1 has only 'duplicate', so with ['duplicate', 'Review::JP'] all 3 notes need updating.
results.tag.set_text('duplicate review::jp')
assert results.tag.effective_tags() == ['duplicate', 'Review::JP']
assert '3 to update, 0 already have all' in results.checked_label.text()
results.tags.setCurrentIndex(2)  # Only notes missing tags
assert results.targets() == {1, 3, 4}
results.tags.setCurrentIndex(1)  # Only already-tagged notes
assert results.targets() == set()
results.tags.setCurrentIndex(0)
results.tag.clear()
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
prompts = []
real_ask = result_module.askUser
result_module.askUser = lambda msg, **kwargs: (prompts.append(msg), True)[1]
results.tag.set_text('duplicate brand_new')
results.tag_notes()
assert 'duplicate' in col.notes[3].tags and 'brand_new' in col.notes[3].tags
assert 'New tag to be created: brand_new' in prompts[-1]
assert results.tag.text() == 'duplicate brand_new'
assert 'brand_new' in results.tag.collection_tags()
assert notices[-1]['parent'] is results
# Collection tag hook and sync_did_finish refresh open ResultsDialog; closed collection clears stale tags safely.
col.notes[2].tags.append('external_added_tag')
for hook in aqt.gui_hooks.operation_did_execute:
    hook(types.SimpleNamespace(tag=True, note=False, card=False, deck=False, notetype=False, note_text=False, config=False), None)
assert 'external_added_tag' in results.tag.collection_tags()
col.notes[2].tags.append('synced_tag')
for hook in aqt.gui_hooks.sync_did_finish:
    hook()
assert 'synced_tag' in results.tag.collection_tags()
mw.col = None
results.refresh_collection_tags()
assert results.tag.collection_tags() == []
mw.col = col
results.refresh_collection_tags()
assert 'synced_tag' in results.tag.collection_tags()
result_module.askUser = real_ask
# Ticket #7: Bulk move to an existing normal deck from Results.
assert results.deck.currentText() == ''
deck_items = [results.deck.itemText(i) for i in range(results.deck.count())]
assert deck_items == ['A', 'B', 'Duplicates'], deck_items
assert 'Filtered' not in deck_items
assert not results.move_button.isEnabled()
assert results.move_button.text() == 'Move 3 notes', results.move_button.text()
results.deck.setEditText('Duplicates')
results.tags.setCurrentIndex(2)
assert results.move_button.text() == 'Move 0 notes' and not results.move_button.isEnabled()
results.tags.setCurrentIndex(0)
assert results.move_button.text() == 'Move 3 notes' and results.move_button.isEnabled()
# Active deck text search updates automatically when moved notes leave that deck.
results.search.setText('B')
assert not results.items[0].isHidden()
prompts = []
orig_ask = result_module.askUser
result_module.askUser = lambda text, **kwargs: (prompts.append(text), True)[1]
results.move_notes()
result_module.askUser = orig_ask
assert prompts and '4 cards' in prompts[-1] and '3 notes' in prompts[-1] and 'Undo' in prompts[-1], prompts
assert all(c.did == 3 for nid in (1, 3, 4) for c in col.notes[nid].cards())
assert results.result['metadata'][1]['decks'] == ['Duplicates']
assert results.result['metadata'][3]['decks'] == ['Duplicates']
assert results.result['metadata'][4]['decks'] == ['Duplicates']
assert results.items[0].isHidden()
results.search.clear()
assert not results.items[0].isHidden()
# Current group's Notes table Decks column and comparison pane updated in place, checkboxes kept.
note_decks = {results.notes.topLevelItem(i).data(0, result_module.ROLE): results.notes.topLevelItem(i).text(2)
              for i in range(results.notes.topLevelItemCount())}
assert note_decks[1] == 'Duplicates' and note_decks[3] == 'Duplicates', note_decks
assert 'Decks: Duplicates' in results.note_views[0].toPlainText()
assert results.checked[0] == {1, 2, 3, 4}
assert notices[-1]['parent'] is results
# Ticket #8: Invalid/filtered deck warnings, new subdeck creation, and live deck-list sync.
warnings = []
orig_warn = result_module.showWarning
result_module.showWarning = lambda text, **kwargs: warnings.append(text)
results.deck.setEditText('Archive::')
assert results.move_button.isEnabled()
results.move_notes()
assert warnings and 'valid deck path' in warnings[-1].casefold(), warnings
results.deck.setEditText('Filtered')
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
assert 'Archive::Duplicates' in deck_items and 'Filtered' not in deck_items, deck_items
assert results.deck.currentText() == 'Archive::Duplicates'
# External deck changes refresh open Results dropdowns while preserving typed text.
col.decks.id('ExternalDeck')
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
# Empty scans clear old notes, choices, tag picker and detail panes without replacing the window.
scanned = results.result
results.tag.set_text('stale_tag')
empty = dict(scanned, matches=[], metadata={})
results.deck.setEditText('ShouldClear')
results.replace_result(empty)
assert results.tag.text() == ''
assert not results.groups and results.notes.topLevelItemCount() == 0
assert 'No duplicates found in this scan' in results.detail_title.text()
assert all(choice.count() == 0 for choice in results.note_choices)
assert results.deck.currentText() == ''
results.replace_result(scanned)
# Session ignore: immediate, zero config writes, live restore via undo/clear, synced across windows, respected by CSV.
second = ResultsDialog(copy.deepcopy(scanned), browser)
second.show()
app.processEvents()
writes_before_session = len(config_writes)
results.set_checks(True)
results.ignore_selected_for_session()
assert len(config_writes) == writes_before_session
assert not results.groups and not second.groups
assert '1 session-ignored' in results.summary.text()
assert not configuration.get('profiles', {}).get('QA', {}).get('ignored_pairs')
assert results.undo_session_action.isEnabled()
assert results.clear_session_action.isEnabled()
export_path = root / '.qa' / 'export-session-ignored.csv'
result_module.QFileDialog.getSaveFileName = lambda *args: (str(export_path), 'CSV files (*.csv)')
results.export()
assert export_path.read_text(encoding='utf-8-sig').strip().splitlines()[1:] == []
export_path.unlink()
results.undo_last_session_ignore()
assert len(config_writes) == writes_before_session
assert len(results.groups) == 1 and len(second.groups) == 1
assert 'session-ignored' not in results.summary.text()
assert not results.undo_session_action.isEnabled()
assert not results.clear_session_action.isEnabled()
results.export()
assert len(export_path.read_text(encoding='utf-8-sig').strip().splitlines()[1:]) == 1
export_path.unlink()
# Cross-scan restore notice when pair was excluded before the scan ran.
results.set_checks(True)
results.ignore_selected_for_session()
assert len(config_writes) == writes_before_session
rescan = addon.scan_collection(col, fixture.config('within'), [1, 3], ignored=addon.ignore_state.effective_pairs())
assert not rescan['matches']
assert 'ignored_pairs' not in rescan['config']
second.replace_result(rescan)
notices.clear()
tooltip_messages = []
result_module.tooltip = lambda text, *args, **kwargs: tooltip_messages.append(text)
second.clear_session_ignores()
assert len(config_writes) == writes_before_session
assert any('Rerun the scan' in msg for msg in tooltip_messages), tooltip_messages
assert len(results.groups) == 1
# Permanent ignore persists to profile config; CheckerDialog displays both counts and resets independently.
results.set_checks(True)
results.ignore_selected_permanently()
assert len(config_writes) == writes_before_session + 1
assert not results.groups
assert results.detail_title.text() == 'All duplicates from this scan have been resolved.', results.detail_title.text()
assert configuration['profiles']['QA']['ignored_pairs'] == [[1, 3]]
writes_after_permanent = len(config_writes)
addon.ignore_state.ignore_session([(2, 4)])
checker.changed()
assert '1 permanent · 1 session-only' in checker.ignore_label.text(), checker.ignore_label.text()
assert checker.clear_session_action.isEnabled() and checker.clear_permanent_action.isEnabled()
checker.reset_session_ignored()
assert len(config_writes) == writes_after_permanent
assert addon.ignore_state.session_count() == 0
assert configuration['profiles']['QA']['ignored_pairs'] == [[1, 3]]
# profile_will_close clears session ignores while keeping permanent ignores intact (zero config writes).
addon.ignore_state.ignore_session([(2, 4)])
for hook in aqt.gui_hooks.profile_will_close:
    hook()
assert addon.ignore_state.session_count() == 0
assert configuration['profiles']['QA']['ignored_pairs'] == [[1, 3]]
assert not results.isVisible()
checker.changed()
checker.reset_permanent_ignored()
assert configuration['profiles']['QA']['ignored_pairs'] == []
# In-place refresh preserves focus (next/previous visible), remaining checkboxes, review options, and Mining preset banner.
multi_col = fixture.Collection()
multi_col.notes = {
    10: fixture.Note(10, {'Expression': 'alpha', 'ExpressionReading': 'a'}, 'Kiku', 1),
    11: fixture.Note(11, {'Expression': 'alpha', 'ExpressionReading': 'a'}, 'Kiku', 1),
    20: fixture.Note(20, {'Expression': 'beta', 'ExpressionReading': 'b1'}, 'Kiku', 1),
    21: fixture.Note(21, {'Expression': 'beta', 'ExpressionReading': 'b2'}, 'Kiku', 1),
    30: fixture.Note(30, {'Expression': 'gamma', 'ExpressionReading': 'g'}, 'Kiku', 1),
    31: fixture.Note(31, {'Expression': 'gamma', 'ExpressionReading': 'g'}, 'Kiku', 1),
}
multi_cfg = {'operation': 'collection', 'mode': 'all', 'warning_preset': 'Demo',
             'sources': [{'model': 'Kiku', 'field': 'Expression', 'deck': None}]}
multi_result = addon.scan_collection(multi_col, multi_cfg)
multi_dialog = ResultsDialog(copy.deepcopy(multi_result), browser)
multi_dialog.show()
app.processEvents()
multi_dialog.sorting.setCurrentIndex(multi_dialog.sorting.findText('Expression'))
assert [multi_dialog.tree.topLevelItem(i).text(0) for i in range(3)] == ['alpha', 'beta', 'gamma']
assert multi_dialog.review_options['reading-mismatch'].isEnabled()
# Check beta and gamma, focus beta, ignore beta -> focus moves to gamma (next), gamma stays checked.
multi_dialog.tree.topLevelItem(1).setCheckState(0, QtCore.Qt.CheckState.Checked)
multi_dialog.tree.topLevelItem(2).setCheckState(0, QtCore.Qt.CheckState.Checked)
multi_dialog.tree.setCurrentItem(multi_dialog.tree.topLevelItem(1))
# Uncheck gamma's second note so only beta has both notes checked for ignore, while gamma keeps 1 note checked.
gamma_idx = multi_dialog.tree.topLevelItem(2).data(0, result_module.ROLE)
multi_dialog.checked[gamma_idx] = {30}
multi_dialog.sync_checks()
multi_dialog.ignore_selected_for_session()
assert [multi_dialog.tree.topLevelItem(i).text(0) for i in range(2)] == ['alpha', 'gamma']
assert multi_dialog.tree.currentItem().text(0) == 'gamma', multi_dialog.tree.currentItem().text(0)
assert multi_dialog.checked.get(multi_dialog.tree.currentItem().data(0, result_module.ROLE)) == {30}
assert not multi_dialog.review_options['reading-mismatch'].isEnabled()
assert 'Mining preset: Demo' in multi_dialog.stats.text()
# Ignore gamma (last visible) -> focus falls back to alpha (previous visible).
multi_dialog.tree.currentItem().setCheckState(0, QtCore.Qt.CheckState.Checked)
multi_dialog.ignore_selected_for_session()
assert [multi_dialog.tree.topLevelItem(i).text(0) for i in range(1)] == ['alpha']
assert multi_dialog.tree.currentItem().text(0) == 'alpha'
# Ignore final group -> resolved empty state.
multi_dialog.tree.currentItem().setCheckState(0, QtCore.Qt.CheckState.Checked)
multi_dialog.ignore_selected_for_session()
assert not multi_dialog.groups and multi_dialog.notes.topLevelItemCount() == 0
assert multi_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
addon.ignore_state.clear_session()
multi_dialog.close()
# Single-note deletion: Left/Right panel buttons, note-table context menu, Delete key (no-op on group tree),
# Browse editor flush, live pre-check counts, default-No, cancel, stale note, multi-group pruning, CSV & Mining preset.
del_col = fixture.Collection()
del_col.decks = FakeDeckManager({1: 'A', 2: 'B'})
del_col.notes = {
    101: fixture.Note(101, {'Expression': 'alpha', 'ExpressionReading': 'beta'}, 'Kiku', 1, card_reps=[5, 0]),
    102: fixture.Note(102, {'Expression': 'alpha', 'ExpressionReading': 'x'}, 'Kiku', 1, card_reps=[0]),
    103: fixture.Note(103, {'Expression': 'gamma', 'ExpressionReading': 'beta'}, 'Kiku', 1, card_reps=[2]),
    104: fixture.Note(104, {'Expression': 'gamma', 'ExpressionReading': 'beta'}, 'Kiku', 1, card_reps=[0]),
}
del_cfg = {'operation': 'collection', 'mode': 'all', 'warning_preset': 'Mining',
           'sources': [{'model': 'Kiku', 'field': 'Expression', 'deck': None},
                       {'model': 'Kiku', 'field': 'ExpressionReading', 'deck': None}]}
del_result = addon.scan_collection(del_col, del_cfg)
saved_col, col = col, del_col
mw.col = del_col
editor_flushes = []
browser.editor = types.SimpleNamespace(call_after_note_saved=lambda cb: (editor_flushes.append(True), cb()))
prompts = []
next_answer = [False]
orig_ask = result_module.askUser
result_module.askUser = lambda text, **kwargs: (prompts.append((text, kwargs)), next_answer[0])[1]
del_dialog = ResultsDialog(copy.deepcopy(del_result), browser)
del_dialog.show()
app.processEvents()
del_dialog.sorting.setCurrentIndex(del_dialog.sorting.findText('Expression'))
assert [del_dialog.tree.topLevelItem(i).text(0) for i in range(3)] == ['alpha', 'beta', 'gamma']
assert len(del_dialog.note_delete_buttons) == 2
assert all(btn.isEnabled() for btn in del_dialog.note_delete_buttons)
# Delete key on group tree must do nothing.
QtWidgets.QApplication.sendEvent(del_dialog.tree, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Delete, QtCore.Qt.KeyboardModifier.NoModifier))
assert not prompts, 'Delete key on group tree must be a no-op'
# Cancel deletion via Left panel button: confirms Browse flush, defaultno=True, card/reviewed counts, Undo text, and no mutation.
del_dialog.tree.setCurrentItem(del_dialog.tree.topLevelItem(0))  # alpha: notes 102, 101
del_dialog.note_choices[0].setCurrentIndex(del_dialog.note_choices[0].findData(101))
next_answer[0] = False
del_dialog.note_delete_buttons[0].click()
assert len(editor_flushes) == 1
assert prompts[-1][1].get('defaultno') is True
assert '1 note' in prompts[-1][0] and '2 cards' in prompts[-1][0] and '1 with review history' in prompts[-1][0] and 'Undo' in prompts[-1][0]
assert 101 in del_col.notes and len(del_dialog.groups) == 3
# Confirm deletion of note 101 (in alpha & beta): alpha resolves, beta shrinks to {103, 104}, focus advances to beta, Mining banner kept.
next_answer[0] = True
del_dialog.note_delete_buttons[0].click()
assert 101 not in del_col.notes
assert [del_dialog.tree.topLevelItem(i).text(0) for i in range(2)] == ['beta', 'gamma']
assert del_dialog.tree.currentItem().text(0) == 'beta'
assert 'Mining preset: Mining' in del_dialog.stats.text()
# Clearing session ignores after deleting note 101 must never resurrect deleted note 101.
addon.ignore_state.ignore_session([(103, 104)])
addon.ignore_state.clear_session()
assert [del_dialog.tree.topLevelItem(i).text(0) for i in range(2)] == ['beta', 'gamma']
# CSV export excludes deleted note 101.
del_csv = root / '.qa' / 'delete-smoke.csv'
result_module.QFileDialog.getSaveFileName = lambda *args: (str(del_csv), 'CSV files (*.csv)')
del_dialog.export()
assert '101' not in del_csv.read_text(encoding='utf-8-sig')
del_csv.unlink()
# Stale note already deleted externally: Right panel button prunes stale note without error and notifies user.
del del_col.notes[103]
del_dialog.note_choices[1].setCurrentIndex(del_dialog.note_choices[1].findData(103))
prompts_before = len(prompts)
messages_before = len(messages)
del_dialog.note_delete_buttons[1].click()
assert len(prompts) == prompts_before, 'All-stale delete must not ask to delete 0 notes'
assert len(messages) == messages_before + 1 and 'already deleted' in messages[-1][0]
assert not del_dialog.groups
assert del_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
assert all(not btn.isEnabled() for btn in del_dialog.note_delete_buttons)
messages.clear()
# Context menu & Delete key on self.notes.
del_col.notes = {
    201: fixture.Note(201, {'Expression': 'one', 'ExpressionReading': 'r'}, 'Kiku', 1),
    202: fixture.Note(202, {'Expression': 'one', 'ExpressionReading': 'r'}, 'Kiku', 1),
    203: fixture.Note(203, {'Expression': 'one', 'ExpressionReading': 'r'}, 'Kiku', 1),
}
single_source_cfg = {'operation': 'collection', 'mode': 'all',
                     'sources': [{'model': 'Kiku', 'field': 'Expression', 'deck': None}]}
del_dialog.replace_result(addon.scan_collection(del_col, single_source_cfg))
menu_actions = []
orig_menu_exec = result_module.QMenu.exec
def fake_menu_exec(menu, *_args):
    menu_actions.extend(a.text() for a in menu.actions())
    for a in menu.actions():
        if 'Delete' in a.text():
            a.trigger()
result_module.QMenu.exec = fake_menu_exec
item_rect = del_dialog.notes.visualItemRect(del_dialog.notes.topLevelItem(0))
target_nid = del_dialog.notes.topLevelItem(0).data(0, result_module.ROLE)
del_dialog.notes.customContextMenuRequested.emit(item_rect.center())
result_module.QMenu.exec = orig_menu_exec
assert any('Delete note' in text for text in menu_actions), menu_actions
assert target_nid not in del_col.notes and len(del_dialog.groups) == 1
# Delete key on self.notes deletes selected row and resolves the final 2-note group.
remaining_nid = del_dialog.notes.topLevelItem(0).data(0, result_module.ROLE)
del_dialog.notes.setCurrentItem(del_dialog.notes.topLevelItem(0))
QtWidgets.QApplication.sendEvent(del_dialog.notes, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Delete, QtCore.Qt.KeyboardModifier.NoModifier))
assert remaining_nid not in del_col.notes and not del_dialog.groups
assert del_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
del_dialog.close()
# Bulk deletion in Bulk actions: shared targets, tag-input independence, summary label, all-copies warning, partial stale, cancel & confirm.
bulk_col = fixture.Collection()
bulk_col.decks = FakeDeckManager({1: 'A', 2: 'B'})
bulk_col.notes = {
    301: fixture.Note(301, {'Expression': 'alpha', 'ExpressionReading': 'a'}, 'Kiku', 1, card_reps=[3]),
    302: fixture.Note(302, {'Word': 'alpha', 'WordReading': 'a'}, 'Kaishi', 2, card_reps=[0]),
    303: fixture.Note(303, {'Expression': 'beta', 'ExpressionReading': 'b1'}, 'Kiku', 1, card_reps=[1]),
    304: fixture.Note(304, {'Word': 'beta', 'WordReading': 'b2'}, 'Kaishi', 2, card_reps=[0]),
    305: fixture.Note(305, {'Expression': 'gamma', 'ExpressionReading': 'g'}, 'Kiku', 1, card_reps=[0]),
    306: fixture.Note(306, {'Word': 'gamma', 'WordReading': 'g'}, 'Kaishi', 2, card_reps=[0]),
}
bulk_cfg = fixture.config(mode='cross')
bulk_result = addon.scan_collection(bulk_col, bulk_cfg)
col = bulk_col
mw.col = bulk_col
prompts.clear()
bulk_dialog = ResultsDialog(copy.deepcopy(bulk_result), browser)
bulk_dialog.show()
app.processEvents()
assert not bulk_dialog.delete_button.isEnabled()
assert bulk_dialog.delete_button.text() == 'Delete 0 notes…'
bulk_dialog.set_checks(True)
# beta is reading-mismatch so excluded from targets until opted in -> targets = {301, 302, 305, 306}.
assert bulk_dialog.targets() == {301, 302, 305, 306}, bulk_dialog.targets()
assert bulk_dialog.delete_button.isEnabled()
assert bulk_dialog.delete_button.text() == 'Delete 4 notes…'
assert '4 targeted notes' in bulk_dialog.checked_label.text() and 'will be tagged' not in bulk_dialog.checked_label.text()
# Invalid tag text disables Tag button but leaves Delete button enabled and preserves target count.
bulk_dialog.tag.set_text('jp::')
assert not bulk_dialog.tag_button.isEnabled()
assert bulk_dialog.delete_button.isEnabled()
assert '4 targeted notes' in bulk_dialog.checked_label.text(), bulk_dialog.checked_label.text()
bulk_dialog.tag.clear()
# All-copies warning when Both / all sources targets all notes in alpha & gamma (2 groups), cancel leaves state unchanged.
next_answer[0] = False
bulk_dialog.delete_button.click()
assert prompts[-1][1].get('defaultno') is True
assert '4 notes' in prompts[-1][0] and 'ALL copies' in prompts[-1][0] and '2 groups' in prompts[-1][0], prompts[-1][0]
assert len(bulk_col.notes) == 6 and len(bulk_dialog.groups) == 3
# Target Source B only -> targets = {302, 306}, no all-copies warning; make 306 stale (partial stale).
bulk_dialog.side.setCurrentIndex(2)
assert bulk_dialog.targets() == {302, 306}
assert bulk_dialog.delete_button.text() == 'Delete 2 notes…'
del bulk_col.notes[306]
next_answer[0] = True
bulk_dialog.delete_button.click()
assert '1 note (1 card, 0 with review history)' in prompts[-1][0], prompts[-1][0]
assert '1 note was already deleted' in prompts[-1][0], prompts[-1][0]
assert 'ALL copies' not in prompts[-1][0], prompts[-1][0]
assert 302 not in bulk_col.notes and 301 in bulk_col.notes and 305 in bulk_col.notes
# alpha and gamma resolved; only beta (reading-mismatch) remains!
assert [g['value'] for g in bulk_dialog.groups] == ['beta']
# All-stale bulk delete: delete remaining beta notes externally, opt in reading mismatches, click Bulk Delete.
bulk_dialog.side.setCurrentIndex(0)
bulk_dialog.review_options['reading-mismatch'].setChecked(True)
assert bulk_dialog.targets() == {303, 304}
del bulk_col.notes[303]
del bulk_col.notes[304]
prompts_before = len(prompts)
messages_before = len(messages)
bulk_dialog.delete_button.click()
assert len(prompts) == prompts_before, 'All-stale bulk delete must not prompt to delete 0 notes'
assert len(messages) == messages_before + 1 and '2 notes were already deleted' in messages[-1][0], messages[-1]
assert not bulk_dialog.groups
assert bulk_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
# Later ignore-state changes from another window must not clobber the resolved empty-state heading.
addon.ignore_state.ignore_session([(9991, 9992)])
assert bulk_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
addon.ignore_state.undo_last_session()
assert bulk_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
messages.clear()
bulk_dialog.close()
result_module.askUser = orig_ask
browser.editor = None
col = saved_col
mw.col = saved_col
assert not messages, messages
second.close()
results.close()
assert len(aqt.gui_hooks.operation_did_execute) == hooks_before
assert results not in result_module._open_results
assert second not in result_module._open_results
col.notes[2].tags.append('after_close_tag')
for hook in aqt.gui_hooks.operation_did_execute:
    hook(types.SimpleNamespace(tag=True, note=False, card=False, deck=False, notetype=False, note_text=False, config=False), None)
assert 'after_close_tag' not in results.tag.collection_tags()
checker.close()
opened = []
addon.CheckerDialog = lambda owner, initial_config=None: types.SimpleNamespace(exec=lambda: (opened.append(owner), 0)[1])
addon.open_duplicate_checker()
assert opened == [browser]
addon.CheckerDialog = real_checker
changes = types.SimpleNamespace(note=True, card=True, deck=False, notetype=False)
addon._expected_add_change = True
previous_generation = addon._live_index.generation
addon._invalidate_live(changes, None)
assert addon._live_index.generation == previous_generation
addon._invalidate_live(changes, None)
assert addon._live_index.generation == previous_generation + 1

# Window controls, frameless body scroll area, screen clamping, proportional split, and maximize persistence.
checker_fit = addon.CheckerDialog(browser)
assert bool(checker_fit.windowFlags() & QtCore.Qt.WindowType.WindowMaximizeButtonHint)
assert not bool(checker_fit.windowFlags() & QtCore.Qt.WindowType.WindowMinimizeButtonHint)
assert checker_fit.body_scroll.frameShape() == QtWidgets.QFrame.Shape.NoFrame
assert not checker_fit.body_scroll.widget().findChildren(QtWidgets.QScrollArea), 'No nested QScrollArea inside CheckerDialog body'
assert not checker_fit.body_scroll.isAncestorOf(checker_fit.find), 'Find button must stay pinned outside scroll area'
checker_fit.close()

results_fit = ResultsDialog(copy.deepcopy(result), browser)
assert bool(results_fit.windowFlags() & QtCore.Qt.WindowType.WindowMaximizeButtonHint)
assert bool(results_fit.windowFlags() & QtCore.Qt.WindowType.WindowMinimizeButtonHint)
results_fit.close()

# Small-screen clamping: dialogs and minimum sizes stay within available screen minus frame margins.
fake_small_screen = types.SimpleNamespace(availableGeometry=lambda: QtCore.QRect(0, 0, 760, 520))
small_browser = QtWidgets.QMainWindow()
small_browser.editor = None
small_browser.selected_notes = lambda: [1, 3]
small_browser.search_for = lambda q: None
small_browser.windowHandle = lambda: None
small_browser.screen = lambda: fake_small_screen

configuration['main_size'] = [1400, 1000]
configuration['main_maximized'] = False
small_checker = addon.CheckerDialog(small_browser)
assert small_checker.width() <= 760 - 16 and small_checker.height() <= 520 - 48, (small_checker.width(), small_checker.height())
assert small_checker.minimumWidth() <= 760 - 16 and small_checker.minimumHeight() <= 520 - 48
assert small_checker.x() >= 0 and small_checker.y() >= 0
small_checker.close()

configuration['results_size'] = [1600, 1100]
configuration['results_maximized'] = False
configuration['results_split'] = [300, 700]
small_results = ResultsDialog(copy.deepcopy(result), small_browser)
small_results.show()
app.processEvents()
assert small_results.width() <= 760 - 16 and small_results.height() <= 520 - 48, (small_results.width(), small_results.height())
assert small_results.minimumWidth() <= 760 - 16 and small_results.minimumHeight() <= 520 - 48
assert small_results.x() >= 0 and small_results.y() >= 0
split = small_results.splitter.sizes()
ratio = split[0] / sum(split)
assert 0.25 <= ratio <= 0.35, (split, ratio)
small_results.close()
small_browser.close()

# Maximized state round-trip preserves normal size instead of overwriting with maximized dimensions.
configuration['main_size'] = [780, 620]
configuration['main_maximized'] = False
max_checker = addon.CheckerDialog(browser)
max_checker.show()
app.processEvents()
normal_main = [max_checker.width(), max_checker.height()]
max_checker.showMaximized()
app.processEvents()
assert max_checker.isMaximized()
max_checker.close()
assert configuration['main_maximized'] is True
assert configuration['main_size'] == normal_main, (configuration['main_size'], normal_main)
reopened_checker = addon.CheckerDialog(browser)
assert bool(reopened_checker.windowState() & QtCore.Qt.WindowState.WindowMaximized)
reopened_checker.showNormal()
app.processEvents()
reopened_checker.close()
assert configuration['main_maximized'] is False

configuration['results_size'] = [920, 620]
configuration['results_maximized'] = False
configuration['results_split'] = [300, 700]
result_module.show_results(copy.deepcopy(result), parent=browser)
res_win = next(dialog for dialog in result_module._open_results if dialog.isVisible())
app.processEvents()
normal_res = [res_win.width(), res_win.height()]
res_win.showMaximized()
app.processEvents()
assert res_win.isMaximized()
# Proportional splitter scaling holds across live resize / maximize transitions.
max_split = res_win.splitter.sizes()
max_ratio = max_split[0] / sum(max_split)
assert 0.25 <= max_ratio <= 0.35, (max_split, max_ratio)
res_win.close()
assert configuration['results_maximized'] is True
assert configuration['results_size'] == normal_res, (configuration['results_size'], normal_res)
result_module.show_results(copy.deepcopy(result), parent=browser)
res_reopened = next(dialog for dialog in result_module._open_results if dialog.isVisible())
app.processEvents()
assert res_reopened.isMaximized()
# Un-maximizing a dialog opened maximized restores its clamped on-screen normal size and proportions.
res_reopened.showNormal()
app.processEvents()
assert not res_reopened.isMaximized()
assert [res_reopened.width(), res_reopened.height()] == normal_res, ([res_reopened.width(), res_reopened.height()], normal_res)
restored_split = res_reopened.splitter.sizes()
restored_ratio = restored_split[0] / sum(restored_split)
assert 0.25 <= restored_ratio <= 0.35, (restored_split, restored_ratio)
res_reopened.close()
assert configuration['results_maximized'] is False

print('PASS: real Qt configuration, previews, preset updates, scope validation, source filtering, split details, tri-state checks, tagging counts/targets, Browser navigation, ignore list, and screen-fit/maximize behavior', flush=True)
