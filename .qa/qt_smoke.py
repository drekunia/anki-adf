import os, sys, types, copy, importlib.util
from pathlib import Path
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
anki_dir = Path(os.environ.get('ANKI_DIR', r'C:\Program Files\Anki'))
qt_dll = os.add_dll_directory(str(anki_dir / 'app_packages' / 'PyQt6' / 'Qt6' / 'bin'))
from PyQt6 import QtWidgets, QtGui, QtCore
app = QtWidgets.QApplication([])
QtGui.QFontDatabase.addApplicationFont(r'C:\Windows\Fonts\segoeui.ttf')
app.setFont(QtGui.QFont('Segoe UI', 9))
root = Path.cwd()
sys.path.insert(0, str(root))
import test_scanning as fixture
col = fixture.Collection()
for note in col.notes.values(): note.tags = ['duplicate'] if note.id == 1 else []
col.models = types.SimpleNamespace(all=lambda: [
    {'name': 'Kiku', 'flds': [{'name': 'Expression'}, {'name': 'ExpressionReading'}]},
    {'name': 'Kaishi', 'flds': [{'name': 'Word'}, {'name': 'WordReading'}]}])
col.decks.all_names_and_ids = lambda: [types.SimpleNamespace(name='A'), types.SimpleNamespace(name='B')]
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
assert 'No duplicates found in this scan' in results.detail_title.text()
assert all(choice.count() == 0 for choice in results.note_choices)
results.replace_result(scanned)
results.set_checks(True)
results.ignore_selected()
assert not results.groups
assert results.detail_title.text() == 'All duplicates from this scan have been resolved.', results.detail_title.text()
assert configuration['profiles']['QA']['ignored_pairs']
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
# Uncheck gamma's second note so only beta has both notes checked for ignore_selected, while gamma keeps 1 note checked.
gamma_idx = multi_dialog.tree.topLevelItem(2).data(0, result_module.ROLE)
multi_dialog.checked[gamma_idx] = {30}
multi_dialog.sync_checks()
multi_dialog.ignore_selected()
assert [multi_dialog.tree.topLevelItem(i).text(0) for i in range(2)] == ['alpha', 'gamma']
assert multi_dialog.tree.currentItem().text(0) == 'gamma', multi_dialog.tree.currentItem().text(0)
assert multi_dialog.checked.get(multi_dialog.tree.currentItem().data(0, result_module.ROLE)) == {30}
assert not multi_dialog.review_options['reading-mismatch'].isEnabled()
assert 'Mining preset: Demo' in multi_dialog.stats.text()
# Ignore gamma (last visible) -> focus falls back to alpha (previous visible).
multi_dialog.tree.currentItem().setCheckState(0, QtCore.Qt.CheckState.Checked)
multi_dialog.ignore_selected()
assert [multi_dialog.tree.topLevelItem(i).text(0) for i in range(1)] == ['alpha']
assert multi_dialog.tree.currentItem().text(0) == 'alpha'
# Ignore final group -> resolved empty state.
multi_dialog.tree.currentItem().setCheckState(0, QtCore.Qt.CheckState.Checked)
multi_dialog.ignore_selected()
assert not multi_dialog.groups and multi_dialog.notes.topLevelItemCount() == 0
assert multi_dialog.detail_title.text() == 'All duplicates from this scan have been resolved.'
multi_dialog.close()
# Single-note deletion: Left/Right panel buttons, note-table context menu, Delete key (no-op on group tree),
# Browse editor flush, live pre-check counts, default-No, cancel, stale note, multi-group pruning, CSV & Mining preset.
del_col = fixture.Collection()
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
assert '4 target notes' in bulk_dialog.checked_label.text() and 'will be tagged' not in bulk_dialog.checked_label.text()
# Invalid tag text with whitespace disables Tag button but leaves Delete button enabled.
bulk_dialog.tag.setText('has space')
assert not bulk_dialog.tag_button.isEnabled()
assert bulk_dialog.delete_button.isEnabled()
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
messages.clear()
bulk_dialog.close()
result_module.askUser = orig_ask
browser.editor = None
col = saved_col
mw.col = saved_col
assert not messages, messages
results.close()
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
