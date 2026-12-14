"""Grouped results, side-by-side note inspection, and explicit bulk actions."""
import copy
import html
from datetime import datetime
import aqt
from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.qt import (QCheckBox, QComboBox, QCompleter, QDialog, QFileDialog, QGroupBox,
                    QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSpinBox, QSplitter,
                    QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, Qt)
from aqt.utils import askUser, qconnect, showInfo, showWarning, tooltip
from .deck_move import execute_deck_move, normal_decks, plan_deck_move
from .duplicate_core import (group_matches, groups_losing_all_notes, normalize,
                             prune_deleted_notes, save_report, tag_targets)
from .browser_window import browser_window, prepare_dialog, save_dialog_state, show_dialog, track_normal_size
from .ignore_state import extract_checked_pairs, partition_restored_pairs
from .preferences import ignore_state, settings, save_settings
from .tag_logic import (TagStateFilter, canonicalize_tags, group_matches_tag_state,
                        merge_note_tags, note_matches_tag_state, partition_tag_status)
from .tag_picker import TagPicker
from .window_fit import scale_split

try:
    from anki.errors import NotFoundError
except ImportError:
    NotFoundError = KeyError

STATUS = {'match': 'Exact text match', 'normalized-match': 'Normalized match',
          'reading-mismatch': 'Reading mismatch', 'spelling-mismatch': 'Spelling mismatch',
          'missing-reading': 'Missing reading'}
REVIEW = {'reading-mismatch', 'spelling-mismatch', 'missing-reading'}
ROLE = Qt.ItemDataRole.UserRole
_open_results = set()


def _plural(count, singular, plural=None):
    return f"{count:,} {singular if count == 1 else (plural or singular + 's')}"


def added(nid):
    try:
        return datetime.fromtimestamp(nid / 1000).astimezone().strftime('%Y-%m-%d %H:%M')
    except (ValueError, OSError, OverflowError):
        return str(nid)


def _format_tag_counts(applied_count, missing_count, already_count, sep=', '):
    if applied_count == 1:
        return f'{missing_count:,} new{sep}{already_count:,} already tagged'
    return f'{missing_count:,} to update{sep}{already_count:,} already have all'


class ResultItem(QTreeWidgetItem):
    def __lt__(self, other):
        column = self.treeWidget().sortColumn()
        if column in (1, 4):
            return (self.data(column, ROLE) or 0) < (other.data(column, ROLE) or 0)
        return self.text(column).casefold() < other.text(column).casefold()


class ResultsTree(QTreeWidget):
    def __init__(self, parent=None, on_delete=None):
        super().__init__(parent)
        self.on_delete = on_delete

    def mousePressEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        self.pressed_state = (item, item.checkState(0)) if item else None
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if self.on_delete and event.key() == Qt.Key.Key_Delete:
            self.on_delete()
            event.accept()
            return
        super().keyPressEvent(event)


class ResultsDialog(QDialog):
    def __init__(self, result, parent=None):
        owner = browser_window(parent)
        super().__init__(owner)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.result = result
        self.raw_matches = list(result['matches'])
        self.base_statistics = self._extract_base_statistics(result)
        self.groups = []
        self.checked, self.items, self.current_group = {}, [], None
        self.updating = False
        self._applying_split = False
        self.setWindowTitle('Advanced Duplicate Finder — Results')
        saved = settings()
        prepare_dialog(
            self,
            owner,
            desired_size=saved.get('results_size'),
            default_size=(1040, 720),
            minimum_size=(640, 460),
            maximized=saved.get('results_maximized', False),
            allow_minimize=True,
        )
        self._saved_split = saved.get('results_split', [400, 640])
        layout = QVBoxLayout(self)
        self.summary = QLabel(self)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.stats = QLabel(self)
        self.stats.setWordWrap(True)
        layout.addWidget(self.stats)
        hint = QLabel('Click a group or note to show it in Browse. Checking a group selects its notes. '
                      'Details, decks and tags are a scan snapshot; deletions support Anki Undo, and rerunning refreshes after edits or Undo.', self)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        line = QHBoxLayout()
        self.search = QLineEdit(self)
        self.search.setPlaceholderText('Filter value, note type, deck or field…')
        self.status = QComboBox(self)
        self.status.addItem('All statuses', None)
        self.status.addItem('Needs review', 'review')
        for value, label in STATUS.items(): self.status.addItem(label, value)
        self.types = QComboBox(self)
        self.types.addItem('All note types', None)
        self.types.addItem('Cross-note-type pairs only', 'cross')
        self.types.addItem('Same-note-type pairs only', 'same')
        line.addWidget(self.search, 2)
        line.addWidget(self.status, 1)
        line.addWidget(self.types, 1)
        layout.addLayout(line)
        line = QHBoxLayout()
        self.tags = QComboBox(self)
        for label, value in [('Any tag state', TagStateFilter.ANY),
                             ('Only already-tagged notes', TagStateFilter.ALREADY_TAGGED),
                             ('Only notes missing tags', TagStateFilter.MISSING_TAGS)]:
            self.tags.addItem(label, value)
        self.tags.setToolTip('Uses the tags entered under Bulk actions. Already-tagged notes have all selected tags; notes missing tags lack at least one. Groups remain visible for context; bulk actions are restricted to notes matching this filter.')
        self.minimum = QSpinBox(self)
        self.minimum.setRange(2, 1000000)
        self.minimum.setValue(2)
        line.addWidget(self.tags)
        line.addWidget(QLabel('Minimum notes:'))
        line.addWidget(self.minimum)
        line.addStretch()
        self.sorting = QComboBox(self)
        for label, value in [('Newest first', (4, True)), ('Oldest first', (4, False)),
                             ('Most notes', (1, True)), ('Expression', (0, False)),
                             ('Note type', (3, False)), ('Match status', (2, False))]:
            self.sorting.addItem(label, value)
        line.addWidget(QLabel('Sort:'))
        line.addWidget(self.sorting)
        layout.addLayout(line)
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.tree = ResultsTree(self)
        self.tree.setHeaderLabels(['Value', 'Notes', 'Status', 'Sources', 'Newest note'])
        self.tree.setAlternatingRowColors(True)
        self.tree.setColumnWidth(0, 110)
        self.tree.setColumnWidth(1, 45)
        self.tree.setColumnWidth(2, 125)
        self.tree.setColumnWidth(3, 120)
        self.tree.setColumnHidden(4, True)
        self.splitter.addWidget(self.tree)
        detail = QWidget(self)
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        self.detail_title = QLabel('Select a duplicate group to inspect its notes.', self)
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_title.setWordWrap(True)
        detail_layout.addWidget(self.detail_title)
        self.notes = ResultsTree(self, on_delete=self.delete_selected_note)
        self.notes.setHeaderLabels(['Note ID', 'Note type', 'Decks', 'Field', 'Spelling', 'Reading', 'Added'])
        self.notes.setAlternatingRowColors(True)
        self.notes.setMaximumHeight(110)
        self.notes.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        detail_layout.addWidget(self.notes)
        self.compare = QSplitter(Qt.Orientation.Horizontal, self)
        self.note_choices, self.note_views, self.note_delete_buttons = [], [], []
        for side in ('Left note', 'Right note'):
            panel = QWidget(self)
            side_layout = QVBoxLayout(panel)
            side_layout.setContentsMargins(0, 0, 0, 0)
            header = QHBoxLayout()
            selector = QComboBox(self)
            selector.setToolTip(side + ': choose any note from the group')
            delete_btn = QPushButton('Delete note…', panel)
            delete_btn.setToolTip(f'Delete the note currently shown in {side} (undoable in Anki).')
            delete_btn.setEnabled(False)
            header.addWidget(selector, 1)
            header.addWidget(delete_btn)
            viewer = QTextBrowser(self)
            viewer.setOpenExternalLinks(False)
            viewer.setOpenLinks(False)
            side_layout.addLayout(header)
            side_layout.addWidget(viewer, 1)
            self.note_choices.append(selector)
            self.note_views.append(viewer)
            self.note_delete_buttons.append(delete_btn)
            self.compare.addWidget(panel)
            qconnect(selector.currentIndexChanged, self.render_details)
            qconnect(delete_btn.clicked, lambda _=False, s=selector: self.delete_choice_note(s))
        detail_layout.addWidget(self.compare, 2)
        self.splitter.addWidget(detail)
        self._apply_split(self.width())
        qconnect(self.splitter.splitterMoved, self._splitter_moved)
        layout.addWidget(self.splitter, 1)
        line = QHBoxLayout()
        check, clear = QPushButton('Select visible groups', self), QPushButton('Clear selection', self)
        self.ignore_button = QPushButton('Ignore selected overlaps', self)
        ignore_menu = QMenu(self.ignore_button)
        self.ignore_session_action = ignore_menu.addAction('Ignore for this session')
        self.ignore_permanent_action = ignore_menu.addAction('Ignore permanently…')
        ignore_menu.addSeparator()
        self.undo_session_action = ignore_menu.addAction('Undo last session ignore')
        self.clear_session_action = ignore_menu.addAction('Clear session ignores (0)')
        self.ignore_button.setMenu(ignore_menu)
        line.addWidget(check)
        line.addWidget(clear)
        line.addWidget(self.ignore_button)
        line.addStretch()
        layout.addLayout(line)
        bulk = QGroupBox('Bulk actions — apply to checked notes in visible groups', self)
        bulk_layout = QVBoxLayout(bulk)
        line = QHBoxLayout()
        self.side = QComboBox(self)
        self.side.addItem('Both / all sources', None)
        for i, source in enumerate(result.get('config', {}).get('sources', [])):
            label = f"Source {chr(65 + i)}" if result.get('config', {}).get('mode') == 'cross' else f"Field {i + 1}"
            self.side.addItem(f"{label}: {source.get('model') or 'Any type'} → {source['field']}", i)
        line.addWidget(QLabel('Target:'))
        line.addWidget(self.side, 1)
        bulk_layout.addLayout(line)
        line = QHBoxLayout()
        self.review_options = {}
        statuses = {match['status'] for match in result['matches']}
        for status, label in [('reading-mismatch', 'Include reading mismatches'),
                              ('spelling-mismatch', 'Include spelling mismatches'),
                              ('missing-reading', 'Include missing readings')]:
            box = QCheckBox(label, self)
            box.setEnabled(status in statuses)
            box.setToolTip('Disabled when this scan has no results in this category.')
            self.review_options[status] = box
            line.addWidget(box)
            qconnect(box.toggled, self.update_checked)
        bulk_layout.addLayout(line)
        line = QHBoxLayout()
        self.tag = TagPicker(self)
        self.tag.setToolTip('Enter space-separated tags or pick from collection tags. Leave empty to use the default tag: duplicate.')
        self.tag_button = QPushButton('Tag 0 notes', self)
        line.addWidget(QLabel('Tags:'))
        line.addWidget(self.tag, 1)
        line.addWidget(self.tag_button)
        bulk_layout.addLayout(line)
        line = QHBoxLayout()
        self.deck = QComboBox(self)
        self.deck.setEditable(True)
        self.deck.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.deck.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.deck.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.deck.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.deck.lineEdit().setPlaceholderText('Choose or enter destination deck…')
        self.refresh_decks(preserve_text=False)
        self.move_button = QPushButton('Move 0 notes', self)
        line.addWidget(QLabel('Deck:'))
        line.addWidget(self.deck, 1)
        line.addWidget(self.move_button)
        bulk_layout.addLayout(line)
        line = QHBoxLayout()
        self.checked_label = QLabel(self)
        self.checked_label.setWordWrap(True)
        self.delete_button = QPushButton('Delete 0 notes…', self)
        self.delete_button.setToolTip('Delete eligible target notes in visible checked groups (undoable in Anki).')
        line.addWidget(self.checked_label, 1)
        line.addWidget(self.delete_button)
        bulk_layout.addLayout(line)
        layout.addWidget(bulk)
        line = QHBoxLayout()
        search_again = QPushButton('Search again…', self)
        search_again.setToolTip('Close these results and reopen the search settings for another scan.')
        export = QPushButton('Export CSV…', self)
        close = QPushButton('Close', self)
        for button in (search_again, export, close): line.addWidget(button)
        layout.addLayout(line)
        self.export_status = QLabel(self)
        self.export_status.setWordWrap(True)
        self.export_status.hide()
        layout.addWidget(self.export_status)
        qconnect(self.tree.currentItemChanged, self.group_changed)
        qconnect(self.tree.itemClicked, self.group_clicked)
        qconnect(self.tree.itemChanged, self.group_checked)
        qconnect(self.notes.itemClicked, self.note_clicked)
        qconnect(self.notes.itemChanged, self.note_checked)
        qconnect(self.notes.customContextMenuRequested, self.notes_context_menu)
        for control, signal in [(self.search, 'textChanged'), (self.status, 'currentIndexChanged'),
                                (self.types, 'currentIndexChanged'), (self.tags, 'currentIndexChanged'),
                                (self.minimum, 'valueChanged')]:
            qconnect(getattr(control, signal), self.filter)
        qconnect(self.tag.changed, self.filter)
        qconnect(self.tag.about_to_open, self.refresh_collection_tags)
        qconnect(self.deck.editTextChanged, self.update_checked)
        qconnect(self.side.currentIndexChanged, self.update_checked)
        qconnect(self.sorting.currentIndexChanged, self.apply_sort)
        qconnect(check.clicked, lambda: self.set_checks(True))
        qconnect(clear.clicked, lambda: self.set_checks(False))
        qconnect(self.ignore_session_action.triggered, self.ignore_selected_for_session)
        qconnect(self.ignore_permanent_action.triggered, self.ignore_selected_permanently)
        qconnect(self.undo_session_action.triggered, self.undo_last_session_ignore)
        qconnect(self.clear_session_action.triggered, self.clear_session_ignores)
        qconnect(export.clicked, self.export)
        qconnect(search_again.clicked, self.search_again)
        qconnect(self.tag_button.clicked, self.tag_notes)
        qconnect(self.move_button.clicked, self.move_notes)
        qconnect(self.delete_button.clicked, self.bulk_delete_notes)
        qconnect(close.clicked, self.close)
        qconnect(self.finished, self._on_finished)
        _open_results.add(self)
        ignore_state.subscribe(self._on_ignore_state_changed)
        self._last_valid_effective_tags = self.tag.effective_tags()
        self.refresh_collection_tags()
        self._apply_ignore_state()
        self.populate()

    def _clear_details(self, title):
        self.current_group = None
        self.notes.clear()
        self.detail_title.setText(title)
        for viewer in self.note_views: viewer.clear()
        for selector in self.note_choices: selector.clear()
        for button in self.note_delete_buttons: button.setEnabled(False)

    def _sync_review_options(self, reset=False):
        statuses = {match['status'] for match in self.result['matches']}
        for status, box in self.review_options.items():
            available = status in statuses
            box.setEnabled(available)
            if reset or not available:
                box.setChecked(False)

    def _capture_view_state(self):
        visible_order = [
            self.groups[self.tree.topLevelItem(i).data(0, ROLE)]['value']
            for i in range(self.tree.topLevelItemCount())
            if not self.tree.topLevelItem(i).isHidden()
        ]
        current_value, current_pos = None, None
        if self.current_group is not None and self.current_group < len(self.groups):
            current_value = self.groups[self.current_group]['value']
            if current_value in visible_order:
                current_pos = visible_order.index(current_value)
        checked_by_value = {
            self.groups[idx]['value']: set(nids)
            for idx, nids in self.checked.items() if nids and idx < len(self.groups)
        }
        return {'visible_order': visible_order, 'current_value': current_value,
                'current_pos': current_pos, 'checked_by_value': checked_by_value}

    def _pick_focus_item(self, visible_items, state):
        if state is None:
            return visible_items[0]
        by_value = {self.groups[item.data(0, ROLE)]['value']: item for item in visible_items}
        if state['current_value'] in by_value:
            return by_value[state['current_value']]
        pos = state['current_pos']
        if pos is not None:
            for value in state['visible_order'][pos + 1:]:
                if value in by_value:
                    return by_value[value]
            for value in reversed(state['visible_order'][:pos]):
                if value in by_value:
                    return by_value[value]
        return visible_items[0]

    def _extract_base_statistics(self, result):
        stats = result.get('statistics')
        if stats:
            return copy.deepcopy(stats)
        return [{'notes': stat['notes']} for stat in result.get('overlap', [])]

    def _apply_ignore_state(self):
        active_matches, overlap = ignore_state.apply_to_snapshot(
            self.raw_matches, self.result.get('metadata', {}), self.base_statistics
        )
        self.result['matches'] = active_matches
        if self.base_statistics:
            self.result['overlap'] = overlap

    def _prune_deleted(self, deleted_ids):
        deleted = set(deleted_ids)
        self.raw_matches = [
            match for match in self.raw_matches
            if match['left_note_id'] not in deleted and match['right_note_id'] not in deleted
        ]
        self.result = prune_deleted_notes(self.result, deleted)

    def _on_ignore_state_changed(self):
        had_groups = bool(self.groups)
        self._apply_ignore_state()
        self.populate(preserve=had_groups)

    def _update_ignore_controls(self):
        session_count = ignore_state.session_count()
        self.undo_session_action.setEnabled(ignore_state.can_undo_session())
        self.clear_session_action.setText(f'Clear session ignores ({session_count:,})')
        self.clear_session_action.setEnabled(session_count > 0)

    def populate(self, preserve=False):
        state = self._capture_view_state() if preserve else None
        checked_by_value = state['checked_by_value'] if state else {}
        self.updating = True
        self.groups = group_matches(self.result['matches'])
        self.tree.clear()
        self.items, self.checked, self.current_group = [], {}, None
        for index, group in enumerate(self.groups):
            item = ResultItem(self.tree, [group['value'], str(len(group['notes'])),
                ', '.join(STATUS[s] for s in sorted(group['statuses'])),
                ' ↔ '.join(sorted({note['model'] for note in group['notes'].values()})), added(max(group['notes']))])
            item.setData(0, ROLE, index)
            item.setData(1, ROLE, len(group['notes']))
            item.setData(4, ROLE, max(group['notes']))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            kept = checked_by_value.get(group['value'], set()) & set(group['notes']) if preserve else set()
            if kept:
                self.checked[index] = kept
                check_state = Qt.CheckState.Checked if len(kept) == len(group['notes']) else Qt.CheckState.PartiallyChecked
            else:
                check_state = Qt.CheckState.Unchecked
            item.setCheckState(0, check_state)
            item.setToolTip(0, group['value'])
            for column in range(1, 5):
                item.setToolTip(column, item.text(column))
            self.items.append(item)
        self.tree.setSortingEnabled(True)
        self.apply_sort()
        affected = {nid for group in self.groups for nid in group['notes']}
        review = sum(bool(group['statuses'] & REVIEW) for group in self.groups)
        session_count = ignore_state.session_count()
        summary = f"{len(self.groups):,} groups · {len(affected):,} affected notes · {review:,} need review · {self.result['note_count']:,} notes scanned"
        if session_count:
            summary += f" · {session_count:,} session-ignored"
        self.summary.setText(summary)
        self._update_ignore_controls()
        overlap = self.result.get('overlap', [])
        self.stats.setText('Source overlap: ' + ' · '.join(f"{i+1}: {stat['matched']:,}/{stat['notes']:,} notes ({stat['percent']:.1f}%)" for i, stat in enumerate(overlap)) if overlap else '')
        if self.result.get('config', {}).get('warning_preset'):
            self.stats.setText('Mining preset: ' + self.result['config']['warning_preset'] + ' · ' + self.stats.text())
        self._sync_review_options(reset=False)
        self.updating = False
        self.filter()
        if not self.groups:
            self._clear_details('All duplicates from this scan have been resolved.' if preserve else 'No duplicates found in this scan. Try a broader scope or different fields.')
            return
        visible_items = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount()) if not self.tree.topLevelItem(i).isHidden()]
        if not visible_items:
            self._clear_details('Select a duplicate group to inspect its notes.')
            return
        target = self._pick_focus_item(visible_items, state)
        self.tree.setCurrentItem(target)
        if self.current_group != target.data(0, ROLE):
            self.group_changed(target, None)

    def search_again(self):
        from . import _open_from_browser
        browser, config = self.parentWidget(), self.result.get('config')
        self.close()
        _open_from_browser(browser, initial_config=config)

    def replace_result(self, result):
        if not self.isVisible():
            return
        self.updating = True
        self.result = result
        self.raw_matches = list(result['matches'])
        self.base_statistics = self._extract_base_statistics(result)
        self._apply_ignore_state()
        self.search.clear()
        self.tag.clear()
        self.refresh_collection_tags()
        for combo in (self.status, self.types, self.tags):
            combo.setCurrentIndex(0)
        self.minimum.setValue(2)
        self.side.clear()
        self.side.addItem('Both / all sources', None)
        for i, source in enumerate(result.get('config', {}).get('sources', [])):
            label = f"Source {chr(65 + i)}" if result.get('config', {}).get('mode') == 'cross' else f"Field {i + 1}"
            self.side.addItem(f"{label}: {source.get('model') or 'Any type'} → {source['field']}", i)
        self._sync_review_options(reset=True)
        self.export_status.hide()
        self.refresh_decks(preserve_text=False)
        self.populate()
        self.raise_()
        self.activateWindow()

    def apply_sort(self, *_):
        column, descending = self.sorting.currentData()
        self.tree.sortItems(column, Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder)

    def group_changed(self, item, _previous):
        if self.updating or item is None: return
        self.current_group = item.data(0, ROLE)
        group = self.groups[self.current_group]
        self.detail_title.setText(f"{group['value']} · {len(group['notes'])} notes")
        self.updating = True
        self.notes.clear()
        for nid, note in sorted(group['notes'].items(), reverse=True):
            meta = self.result.get('metadata', {}).get(nid, {})
            row = QTreeWidgetItem(self.notes, [str(nid), note['model'], ', '.join(meta.get('decks', [])),
                ', '.join(sorted(note['fields'])), ', '.join(sorted(note['spelling'])),
                ', '.join(sorted(note['reading'])), added(nid)])
            row.setData(0, ROLE, nid)
            row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(0, Qt.CheckState.Checked if nid in self.checked.get(self.current_group, set()) else Qt.CheckState.Unchecked)
            for col in range(7): row.setToolTip(col, row.text(col))
        for i, selector in enumerate(self.note_choices):
            selector.blockSignals(True)
            selector.clear()
            for nid, note in sorted(group['notes'].items(), reverse=True):
                selector.addItem(f"{note['model']} · #{nid}", nid)
            selected = min(i, selector.count()-1)
            if i == 1 and selector.count() > 1:
                first_model = group['notes'][selector.itemData(0)]['model']
                selected = next((j for j in range(1, selector.count())
                                 if group['notes'][selector.itemData(j)]['model'] != first_model), 1)
            selector.setCurrentIndex(selected)
            selector.blockSignals(False)
        self.updating = False
        self.render_details()

    def render_details(self, *_):
        for selector, viewer, button in zip(self.note_choices, self.note_views, self.note_delete_buttons):
            nid = selector.currentData()
            button.setEnabled(nid is not None)
            if nid is None:
                viewer.clear()
                continue
            meta = self.result.get('metadata', {}).get(nid, {})
            fields = meta.get('fields', {})
            output = [f'<p><b>#{nid}</b> · Added {html.escape(added(nid))}</p>',
                      '<p>Decks: ' + html.escape(', '.join(meta.get('decks', []))) + '</p>',
                      '<p>Tags: ' + html.escape(' '.join(meta.get('tags', []))) + '</p>']
            for name, value in fields.items():
                plain = normalize(value, {'html': True, 'unicode': False, 'whitespace': False})
                output.append('<h4>' + html.escape(name) + '</h4><p>' + html.escape(plain).replace('\n', '<br>') + '</p>')
            viewer.setHtml(''.join(output))

    def refresh_collection_tags(self):
        col = getattr(mw, 'col', None)
        tags_manager = getattr(col, 'tags', None) if col is not None else None
        if tags_manager is None or not hasattr(tags_manager, 'all'):
            self.tag.set_collection_tags([])
            return
        try:
            tags = tags_manager.all()
        except Exception:
            self.tag.set_collection_tags([])
            return
        self.tag.set_collection_tags(tags)

    def _filter_effective_tags(self):
        parsed = self.tag.parsed()
        if parsed.is_valid:
            self._last_valid_effective_tags = parsed.effective_tags
            return parsed.effective_tags
        return self._last_valid_effective_tags

    def filter(self, *_):
        if self.updating:
            return
        text, status, kind, tag_state = self.search.text().casefold(), self.status.currentData(), self.types.currentData(), self.tags.currentData()
        filter_tags = self._filter_effective_tags()
        metadata = self.result.get('metadata', {})
        for item, group in zip(self.items, self.groups):
            content = group['value'] + ' ' + ' '.join(note['model'] + ' ' + ' '.join(note['fields']) + ' ' +
                ' '.join(metadata.get(nid, {}).get('decks', [])) for nid, note in group['notes'].items())
            pair_kinds = {'same' if m['left_model'] == m['right_model'] else 'cross' for m in group['matches']}
            group_tags = [metadata.get(nid, {}).get('tags', []) for nid in group['notes']]
            match = (text in content.casefold() and len(group['notes']) >= self.minimum.value()
                     and (not status or status in group['statuses'] or status == 'review' and bool(group['statuses'] & REVIEW))
                     and (not kind or kind in pair_kinds)
                     and group_matches_tag_state(group_tags, filter_tags, tag_state))
            item.setHidden(not match)
        self.update_checked()

    def group_checked(self, item, column):
        if self.updating or column != 0: return
        index = item.data(0, ROLE)
        self.checked[index] = set(self.groups[index]['notes']) if item.checkState(0) == Qt.CheckState.Checked else set()
        self.sync_checks()

    def note_checked(self, item, column):
        if self.updating or column != 0 or self.current_group is None: return
        selected = self.checked.setdefault(self.current_group, set())
        nid = item.data(0, ROLE)
        if item.checkState(0) == Qt.CheckState.Checked: selected.add(nid)
        else: selected.discard(nid)
        self.sync_checks()

    def sync_checks(self):
        self.updating = True
        for index, item in enumerate(self.items):
            selected = self.checked.get(index, set())
            state = Qt.CheckState.Unchecked if not selected else (Qt.CheckState.Checked if len(selected) == len(self.groups[index]['notes']) else Qt.CheckState.PartiallyChecked)
            item.setCheckState(0, state)
        if self.current_group is not None:
            for i in range(self.notes.topLevelItemCount()):
                row = self.notes.topLevelItem(i)
                row.setCheckState(0, Qt.CheckState.Checked if row.data(0, ROLE) in self.checked.get(self.current_group, set()) else Qt.CheckState.Unchecked)
        self.updating = False
        self.update_checked()

    def set_checks(self, checked):
        for i, item in enumerate(self.items):
            if not checked or not item.isHidden(): self.checked[i] = set(self.groups[i]['notes']) if checked else set()
        self.sync_checks()

    def checked_groups(self):
        return [(self.groups[i], self.checked.get(i, set())) for i, item in enumerate(self.items)
                if not item.isHidden() and self.checked.get(i)]

    def targets(self):
        ids = set()
        kind, status = self.types.currentData(), self.status.currentData()
        for group, checked in self.checked_groups():
            matches = [m for m in group['matches']
                       if (not kind or ('same' if m['left_model'] == m['right_model'] else 'cross') == kind)
                       and (not status or m['status'] == status or status == 'review' and m['status'] in REVIEW)]
            ids.update(checked.intersection(tag_targets(matches,
                include_reading=self.review_options['reading-mismatch'].isChecked(),
                include_spelling=self.review_options['spelling-mismatch'].isChecked(),
                include_missing=self.review_options['missing-reading'].isChecked(), only_source=self.side.currentData())))
        tag_state = self.tags.currentData()
        if tag_state != TagStateFilter.ANY:
            filter_tags = self._filter_effective_tags()
            ids = {nid for nid in ids if note_matches_tag_state(self.result['metadata'][nid]['tags'], filter_tags, tag_state)}
        return ids

    def refresh_decks(self, preserve_text=True):
        text = self.deck.currentText() if preserve_text else ''
        self.deck.blockSignals(True)
        self.deck.clear()
        if mw.col is not None:
            for name in normal_decks(mw.col):
                self.deck.addItem(name, name)
        self.deck.setCurrentIndex(-1)
        self.deck.setEditText(text)
        self.deck.blockSignals(False)

    def refresh_notes_decks(self):
        if self.current_group is None:
            return
        metadata = self.result.get('metadata', {})
        self.updating = True
        for i in range(self.notes.topLevelItemCount()):
            row = self.notes.topLevelItem(i)
            nid = row.data(0, ROLE)
            decks_text = ', '.join(metadata.get(nid, {}).get('decks', []))
            row.setText(2, decks_text)
            row.setToolTip(2, decks_text)
        self.updating = False

    def update_checked(self, *_):
        if self.updating:
            return
        ids = self.targets()
        parsed = self.tag.parsed()
        groups = len(self.checked_groups())
        checked = len({nid for _, selected in self.checked_groups() for nid in selected})
        self.tag_button.setText(f'Tag {len(ids):,} notes')
        self.move_button.setText(f'Move {len(ids):,} notes')
        self.move_button.setEnabled(bool(ids) and bool(self.deck.currentText().strip()))
        self.delete_button.setText(f"Delete {_plural(len(ids), 'note')}…")
        self.delete_button.setEnabled(bool(ids))
        if not parsed.is_valid:
            bad = ', '.join(f'"{t}"' for t in parsed.invalid_tags)
            self.checked_label.setText(f'{groups:,} groups selected · {checked:,} notes checked · Invalid tag: {bad} (empty :: segment)')
            self.tag_button.setEnabled(False)
            return
        effective = parsed.effective_tags
        note_tags = {nid: self.result.get('metadata', {}).get(nid, {}).get('tags', []) for nid in ids}
        already, missing = partition_tag_status(note_tags, effective)
        counts = _format_tag_counts(len(effective), len(missing), len(already))
        self.checked_label.setText(f'{groups:,} groups selected · {checked:,} notes checked · {len(ids):,} targeted notes ({counts})')
        self.tag_button.setEnabled(bool(ids) and bool(effective))

    def group_clicked(self, item, _column):
        state = getattr(self.tree, 'pressed_state', None)
        if state and state[0] is item and state[1] != item.checkState(0): return
        self.open_group(item.data(0, ROLE))

    def note_clicked(self, item, _column):
        state = getattr(self.notes, 'pressed_state', None)
        if state and state[0] is item and state[1] != item.checkState(0): return
        self.open_ids([item.data(0, ROLE)])

    def open_group(self, index):
        if index is not None: self.open_ids(sorted(self.groups[index]['notes']))

    def _after_browser_saved(self, callback):
        browser = self.parentWidget()
        if browser is not None and getattr(browser, 'editor', None) is not None:
            browser.editor.call_after_note_saved(callback)
        else:
            callback()

    def open_ids(self, ids):
        browser = self.parentWidget()
        def show_notes():
            browser.search_for('nid:' + ','.join(map(str, ids)))
            browser_window(browser)
        self._after_browser_saved(show_notes)

    def ignore_selected_for_session(self):
        pairs = extract_checked_pairs(self.checked_groups())
        if not pairs:
            showInfo('Check both notes of an overlap, or check an entire group, to ignore it.')
            return
        added = ignore_state.ignore_session(pairs)
        if added:
            noun = 'overlap' if len(added) == 1 else 'overlaps'
            tooltip(f'Ignored {len(added):,} {noun} for this session.', parent=self)

    def ignore_selected_permanently(self):
        pairs = extract_checked_pairs(self.checked_groups())
        if not pairs:
            showInfo('Check both notes of an overlap, or check an entire group, to mark it intentional.')
            return
        if not askUser(
            f'Permanently ignore {len(pairs):,} note-pair overlaps in future scans?\n'
            'This applies to all field values shared by each pair. Notes and tags are unchanged.',
            parent=self,
        ):
            return
        ignore_state.ignore_permanent(pairs)

    def undo_last_session_ignore(self):
        restored = ignore_state.undo_last_session()
        if not restored:
            return
        in_snapshot, excluded_before = partition_restored_pairs(restored, self.raw_matches)
        if excluded_before:
            noun = 'overlap' if len(restored) == 1 else 'overlaps'
            tooltip(
                f'Undid {len(restored):,} session-ignored {noun}. '
                'Rerun the scan to show overlaps excluded before this scan.',
                parent=self,
            )
        else:
            noun = 'overlap' if len(in_snapshot) == 1 else 'overlaps'
            tooltip(f'Restored {len(in_snapshot):,} session-ignored {noun}.', parent=self)

    def clear_session_ignores(self):
        cleared = ignore_state.clear_session()
        if not cleared:
            return
        _, excluded_before = partition_restored_pairs(cleared, self.raw_matches)
        noun = 'ignore' if len(cleared) == 1 else 'ignores'
        if excluded_before:
            tooltip(
                f'Cleared {len(cleared):,} session {noun}. '
                'Rerun the scan to show overlaps excluded before this scan.',
                parent=self,
            )
        else:
            tooltip(f'Cleared {len(cleared):,} session {noun}.', parent=self)

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export comparisons', 'anki_duplicates.csv', 'CSV files (*.csv)')
        if not path: return
        if not path.lower().endswith('.csv'): path += '.csv'
        try:
            save_report(path, self.result['matches'])
            self.export_status.setText('CSV exported. Includes all non-ignored comparisons, regardless of filters.')
            self.export_status.show()
        except OSError as exc: showWarning(f'Could not export CSV:\n{exc}', parent=self)

    def tag_notes(self):
        parsed = self.tag.parsed()
        ids = sorted(self.targets())
        if not ids or not parsed.is_valid or not parsed.effective_tags:
            return
        chosen_tags = list(parsed.effective_tags)
        # Re-read tags before confirmation so counts and new-tag warnings do not rely on the snapshot.
        def read_live(col):
            existing = {nid: list(col.get_note(nid).tags) for nid in ids}
            collection_tags = list(col.tags.all()) if hasattr(col, 'tags') and hasattr(col.tags, 'all') else self.tag.collection_tags()
            return existing, collection_tags
        def confirm(payload):
            existing, live_collection_tags = payload
            applied, new_tags = canonicalize_tags(chosen_tags, live_collection_tags)
            already, missing = partition_tag_status(existing, applied)
            counts = _format_tag_counts(len(applied), len(missing), len(already), sep=' · ')
            if len(applied) == 1:
                lines = [f"Tag {len(existing):,} notes with '{applied[0]}'?", counts]
            else:
                lines = [f"Tag {len(existing):,} notes with {len(applied)} tags: {', '.join(applied)}?", counts]
            if new_tags:
                label = 'New tag to be created' if len(new_tags) == 1 else 'New tags to be created'
                lines.append(f"{label}: {', '.join(new_tags)}")
            lines.append('Existing tags are retained. Undo is available in Anki.')
            if not askUser('\n'.join(lines), parent=self):
                return
            def success(_):
                for nid in existing:
                    self.result['metadata'][nid]['tags'] = merge_note_tags(existing[nid], applied)
                self.refresh_collection_tags()
                self.filter()
                self.render_details()
                tooltip(f'Tagged {len(existing):,} notes.', parent=self)
            CollectionOp(parent=self, op=lambda col: col.tags.bulk_add(list(existing), ' '.join(applied))).success(success).failure(
                lambda exc: showWarning(f'Could not apply tags:\n{exc}')).run_in_background()
        QueryOp(parent=self, op=read_live, success=confirm).failure(
            lambda exc: showWarning(f'Could not read current note tags:\n{exc}')).run_in_background()

    def delete_choice_note(self, selector):
        nid = selector.currentData()
        if nid is not None:
            self.delete_notes([nid])

    def delete_selected_note(self):
        item = self.notes.currentItem()
        if item is not None:
            self.delete_notes([item.data(0, ROLE)])

    def notes_context_menu(self, pos):
        item = self.notes.itemAt(pos)
        if item is None:
            return
        nid = item.data(0, ROLE)
        menu = QMenu(self.notes)
        action = menu.addAction('Delete note…')
        qconnect(action.triggered, lambda _=False, target=nid: self.delete_notes([target]))
        menu.exec(self.notes.viewport().mapToGlobal(pos))

    def bulk_delete_notes(self):
        ids = sorted(self.targets())
        if ids:
            self.delete_notes(ids, bulk=True)

    def delete_notes(self, ids, *, bulk=False):
        requested = sorted({nid for nid in ids if nid is not None})
        if not requested:
            return
        def start():
            def inspect(col):
                live, missing = [], []
                cards_count, reviewed_count = 0, 0
                for nid in requested:
                    try:
                        note = col.get_note(nid)
                    except (NotFoundError, KeyError):
                        missing.append(nid)
                        continue
                    cards = note.cards()
                    live.append(nid)
                    cards_count += len(cards)
                    reviewed_count += sum(1 for card in cards if getattr(card, 'reps', 0) > 0)
                return {'live': live, 'missing': missing, 'cards': cards_count, 'reviewed': reviewed_count}

            def confirm(info):
                live, missing = info['live'], info['missing']
                full_groups = 0
                if bulk and live:
                    full_groups = (
                        groups_losing_all_notes(self.groups, set(live) | set(missing))
                        - groups_losing_all_notes(self.groups, missing)
                    )
                if missing:
                    self._prune_deleted(missing)
                    self.populate(preserve=True)
                    if not live:
                        showInfo(f"{_plural(len(missing), 'note was', 'notes were')} already deleted in Anki. Removed from these results.", parent=self)
                        return
                live_count, card_count, reviewed_count = len(live), info['cards'], info['reviewed']
                lines = [f"Delete {_plural(live_count, 'note')} ({_plural(card_count, 'card')}, {reviewed_count:,} with review history)?"]
                if missing:
                    lines.append(f"{_plural(len(missing), 'note was', 'notes were')} already deleted and removed from these results.")
                if full_groups:
                    lines.append(f"Warning: this will delete ALL copies in {_plural(full_groups, 'group')}, leaving 0 notes for those values.")
                lines.append('All cards and review history for deleted notes will be removed. Undo is available in Anki.')
                if not askUser('\n'.join(lines), parent=self, defaultno=True):
                    return
                def success(_):
                    self._prune_deleted(live)
                    self.populate(preserve=True)
                    tooltip(f"Deleted {_plural(live_count, 'note')}.", parent=self)
                CollectionOp(parent=self, op=lambda col: col.remove_notes(live)).success(success).failure(
                    lambda exc: showWarning(f'Could not delete notes:\n{exc}', parent=self)).run_in_background()

            QueryOp(parent=self, op=inspect, success=confirm).failure(
                lambda exc: showWarning(f'Could not inspect target notes:\n{exc}', parent=self)).run_in_background()

        self._after_browser_saved(start)

    def move_notes(self):
        ids, raw_deck = sorted(self.targets()), self.deck.currentText().strip()
        if not ids or not raw_deck:
            return
        def confirm(plan):
            if plan.status == 'invalid':
                showWarning(plan.error, parent=self)
                return
            if plan.status == 'no_notes':
                showInfo('Targeted notes no longer exist in Anki. Rerun the scan to refresh results.', parent=self)
                return
            deck_name = plan.deck_name
            if plan.status == 'noop':
                if plan.already_in_deck_cards:
                    lines = [f"All {_plural(plan.already_in_deck_cards, 'card')} of the targeted notes are already in '{deck_name}'. Nothing to move."]
                else:
                    lines = ['The targeted notes have no cards to move.']
                skipped = plan.skipped_deleted_notes
                if skipped:
                    verb = 'no longer exists and was' if skipped == 1 else 'no longer exist and were'
                    lines.append(f"{_plural(skipped, 'targeted note')} {verb} skipped.")
                showInfo('\n'.join(lines), parent=self)
                return
            cards_count = len(plan.card_ids)
            notes_count = len(plan.moving_note_ids)
            lines = [f"Move {_plural(cards_count, 'card')} (from {_plural(notes_count, 'note')}) to '{deck_name}'?"]
            if plan.already_in_deck_cards:
                lines.append(f"{_plural(plan.already_in_deck_cards, 'card')} already in '{deck_name}' will be skipped.")
            if plan.filtered_deck_cards:
                lines.append(f"{_plural(plan.filtered_deck_cards, 'card')} will be removed from a filtered deck.")
            skipped = plan.skipped_deleted_notes
            if skipped:
                verb = 'no longer exists' if skipped == 1 else 'no longer exist'
                lines.append(f"{_plural(skipped, 'targeted note')} {verb} and will be skipped.")
            if plan.creates_deck:
                lines.append(f"Deck '{deck_name}' does not exist yet and will be created.")
            lines.append("All sibling cards of each targeted note will move together. Undo is available in Anki.")
            if not askUser('\n'.join(lines), parent=self):
                return
            def success(_):
                final_deck = plan.deck_name
                for nid in plan.moving_note_ids:
                    self.result['metadata'][nid]['decks'] = [final_deck]
                if plan.creates_deck:
                    self.refresh_decks(preserve_text=True)
                self.refresh_notes_decks()
                self.filter()
                self.render_details()
                tooltip(f"Moved {_plural(cards_count, 'card')} (from {_plural(notes_count, 'note')}) to '{final_deck}'.", parent=self)
            CollectionOp(parent=self, op=lambda col: execute_deck_move(col, plan)).success(success).failure(
                lambda exc: showWarning(f'Could not move cards:\n{exc}', parent=self)).run_in_background()
        QueryOp(parent=self, op=lambda col: plan_deck_move(col, ids, raw_deck), success=confirm).failure(
            lambda exc: showWarning(f'Could not read current note decks:\n{exc}', parent=self)).run_in_background()

    def _on_finished(self, *_):
        _open_results.discard(self)
        ignore_state.unsubscribe(self._on_ignore_state_changed)
        self.save_geometry()

    def _apply_split(self, width):
        self._applying_split = True
        try:
            self.splitter.setSizes(scale_split(self._saved_split, width))
        finally:
            self._applying_split = False

    def _splitter_moved(self, *_):
        if not self._applying_split:
            sizes = self.splitter.sizes()
            if sum(sizes) > 0:
                self._saved_split = sizes

    def resizeEvent(self, event):
        super().resizeEvent(event)
        track_normal_size(self)
        width = self.splitter.width() or self.width()
        if width > 0:
            self._apply_split(width)

    def save_geometry(self, *_):
        data = save_dialog_state(settings(), self, 'results_size', 'results_maximized')
        sizes = self.splitter.sizes()
        data['results_split'] = sizes if sum(sizes) > 0 else list(self._saved_split)
        save_settings(data)


def show_results(result, parent=None):
    dialog = ResultsDialog(result, parent=browser_window(parent))
    mw.garbage_collect_on_dialog_finish(dialog)
    show_dialog(dialog)
    dialog.raise_()
    dialog.activateWindow()


def _refresh_all_open_results_tags(*_):
    for dialog in list(_open_results):
        dialog.refresh_collection_tags()


def _refresh_all_open_results_decks(*_):
    if mw.col is None:
        return
    for dialog in list(_open_results):
        dialog.refresh_decks(preserve_text=True)


def _refresh_open_results(changes, _handler):
    if getattr(changes, 'tag', False):
        _refresh_all_open_results_tags()
    if getattr(changes, 'deck', False):
        _refresh_all_open_results_decks()


def _refresh_open_results_on_sync(*_):
    _refresh_all_open_results_tags()
    _refresh_all_open_results_decks()


def _close_results():
    for dialog in list(_open_results): dialog.close()


gui_hooks.operation_did_execute.append(_refresh_open_results)
if hasattr(gui_hooks, 'sync_did_finish'):
    gui_hooks.sync_did_finish.append(_refresh_open_results_on_sync)
gui_hooks.profile_will_close.append(_close_results)
