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
assert all(choice.count() == 0 for choice in results.note_choices)
results.replace_result(scanned)
results.set_checks(True)
results.ignore_selected()
assert not results.groups
assert configuration['profiles']['QA']['ignored_pairs']
assert not messages, messages
results.close()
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
