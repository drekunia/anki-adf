"""Reusable pure-Qt multi-tag picker with per-token autocomplete and checkable popover."""
from contextlib import contextmanager
from aqt.qt import (QCompleter, QEvent, QFrame, QGuiApplication, QHBoxLayout, QLabel,
                    QLineEdit, QListWidget, QListWidgetItem, QModelIndex, QPoint,
                    QPushButton, QSizePolicy, QStringListModel, QToolButton,
                    QVBoxLayout, QWidget, Qt, pyqtSignal)
from aqt.utils import qconnect
from .tag_logic import (DEFAULT_TAG, autocomplete_candidates, dedupe_tags,
                        filter_popover_tags, parse_tags, replace_token_at_cursor,
                        toggle_tag_in_text)


class _TagLineEdit(QLineEdit):
    """QLineEdit with per-token MatchContains autocomplete and safe Enter/Space rules."""

    def __init__(self, owner):
        super().__init__(owner)
        self._owner = owner
        self._model = QStringListModel(self)
        self._completer = QCompleter(self._model, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._completer.setWidget(self)
        # Installed after setWidget so it runs before QCompleter's own popup filter.
        self._completer.popup().installEventFilter(self)
        qconnect(self._completer.activated, self._insert_completion)
        qconnect(self.textEdited, self._update_completions)

    def _popup_visible(self):
        return self._completer.popup().isVisible()

    def focusInEvent(self, event):
        self._owner.about_to_open.emit()
        super().focusInEvent(event)

    def _update_completions(self, *_):
        token, candidates = autocomplete_candidates(
            self.text(), self.cursorPosition(), self._owner.collection_tags()
        )
        if not token or not candidates:
            self._completer.popup().hide()
            return
        self._model.setStringList(candidates)
        self._completer.setCompletionPrefix(token)
        if self._completer.completionCount() == 0:
            self._completer.popup().hide()
            return
        rect = self.cursorRect()
        popup = self._completer.popup()
        content_width = popup.sizeHintForColumn(0) + popup.verticalScrollBar().sizeHint().width() + self.fontMetrics().height()
        rect.setWidth(max(self.width(), content_width))
        self._completer.complete(rect)
        popup.setCurrentIndex(QModelIndex())

    def _insert_completion(self, completion):
        new_text, new_cursor = replace_token_at_cursor(self.text(), self.cursorPosition(), completion)
        self.setText(new_text)
        self.setCursorPosition(new_cursor)
        self._completer.popup().hide()

    def _handle_popup_key(self, event):
        key = event.key()
        popup = self._completer.popup()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            index = popup.currentIndex()
            if index.isValid() and index.data():
                self._insert_completion(index.data())
            else:
                popup.hide()
            event.accept()
            return True
        if key == Qt.Key.Key_Tab:
            index = popup.currentIndex()
            completion = index.data() if index.isValid() else self._completer.currentCompletion()
            if completion:
                self._insert_completion(completion)
                event.accept()
                return True
        elif key == Qt.Key.Key_Escape:
            popup.hide()
            event.accept()
            return True
        elif key == Qt.Key.Key_Space:
            popup.hide()
            super().keyPressEvent(event)
            return True
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            model = popup.model()
            count = model.rowCount() if model is not None else 0
            if count > 0:
                row = popup.currentIndex().row()
                if key == Qt.Key.Key_Down:
                    next_row = 0 if row < 0 else min(row + 1, count - 1)
                else:
                    next_row = count - 1 if row <= 0 else row - 1
                popup.setCurrentIndex(model.index(next_row, 0))
                event.accept()
                return True
        return False

    def eventFilter(self, obj, event):
        if obj is self._completer.popup() and event.type() == QEvent.Type.KeyPress and self._popup_visible():
            if self._handle_popup_key(event):
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if self._popup_visible() and self._handle_popup_key(event):
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)


class _TagPopover(QFrame):
    """Searchable checkable multi-select popover synced with TagPicker."""

    ROLE = Qt.ItemDataRole.UserRole

    def __init__(self, owner):
        super().__init__(owner, Qt.WindowType.Popup)
        self._owner = owner
        self._anchor = owner
        self._syncing = False
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Raised)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        self.filter_edit = QLineEdit(self)
        self.filter_edit.setPlaceholderText("Filter tags…")
        layout.addWidget(self.filter_edit)
        self.add_button = QPushButton(self)
        self.add_button.hide()
        layout.addWidget(self.add_button)
        self.list_widget = QListWidget(self)
        self.list_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.list_widget.setMinimumHeight(0)
        layout.addWidget(self.list_widget, 1)
        footer = QHBoxLayout()
        self.selection_label = QLabel(self)
        self.clear_button = QPushButton("Clear", self)
        footer.addWidget(self.selection_label, 1)
        footer.addWidget(self.clear_button)
        layout.addLayout(footer)
        qconnect(self.filter_edit.textChanged, self._apply_filter)
        qconnect(self.filter_edit.returnPressed, self._add_filtered_tag)
        qconnect(self.add_button.clicked, self._add_filtered_tag)
        qconnect(self.list_widget.itemChanged, self._item_toggled)
        qconnect(self.clear_button.clicked, self._clear_all)

    @contextmanager
    def _guard_sync(self):
        previous = self._syncing
        self._syncing = True
        try:
            yield
        finally:
            self._syncing = previous

    def sync_from_owner(self):
        if self.isVisible() and not self._syncing:
            self.refresh()

    def _position_for_anchor(self, anchor):
        metrics = self.fontMetrics()
        row_height = max(self.list_widget.sizeHintForRow(0), metrics.height() + 8)
        margins = self.layout().contentsMargins()
        spacing = self.layout().spacing()
        chrome_height = (
            self.filter_edit.sizeHint().height()
            + (self.add_button.sizeHint().height() + spacing if self.add_button.isVisible() else 0)
            + max(self.selection_label.sizeHint().height(), self.clear_button.sizeHint().height())
            + margins.top()
            + margins.bottom()
            + spacing * 2
            + self.frameWidth() * 2
        )
        visible_rows = max(3, min(8, self.list_widget.count() or 5))
        desired_height = chrome_height + row_height * visible_rows + self.list_widget.frameWidth() * 2
        min_width = max(
            anchor.width(),
            metrics.horizontalAdvance("M") * 24,
            self.filter_edit.sizeHint().width(),
            self.clear_button.sizeHint().width() + self.selection_label.sizeHint().width() + margins.left() + margins.right() + spacing * 3,
        )
        screen = anchor.screen() or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        below_origin = anchor.mapToGlobal(QPoint(0, anchor.height()))
        above_origin = anchor.mapToGlobal(QPoint(0, 0))
        if avail is not None:
            width = min(min_width, max(120, avail.width() - 16))
            space_below = avail.bottom() - below_origin.y() + 1
            space_above = above_origin.y() - avail.top()
            place_below = space_below >= desired_height or space_below >= space_above
            available_height = space_below if place_below else space_above
            max_height = min(avail.height() - 16, max(chrome_height + row_height * 2, available_height))
            height = min(desired_height, max_height)
            if place_below:
                y = max(avail.top(), min(below_origin.y(), avail.bottom() - height + 1))
            else:
                y = max(avail.top(), above_origin.y() - height)
            x = max(avail.left(), min(below_origin.x(), avail.right() - width + 1))
        else:
            width, height = min_width, desired_height
            x, y = below_origin.x(), below_origin.y()
        self.list_widget.setMaximumHeight(max(row_height * 2, height - chrome_height))
        self.resize(width, height)
        self.move(x, y)

    def open_below(self, anchor):
        self._anchor = anchor
        self.filter_edit.blockSignals(True)
        self.filter_edit.clear()
        self.filter_edit.blockSignals(False)
        self.refresh()
        self._position_for_anchor(anchor)
        self.show()
        self.filter_edit.setFocus()

    def _add_checkable_item(self, label, tag, checked):
        item = QListWidgetItem(label, self.list_widget)
        item.setData(self.ROLE, tag)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def refresh(self):
        with self._guard_sync():
            self.list_widget.clear()
            parsed = self._owner.parsed()
            entered = set() if parsed.is_default else {tag.casefold() for tag in parsed.effective_tags}
            new_tags = [] if parsed.is_default else list(parsed.new_tags)
            for tag in new_tags:
                self._add_checkable_item(f"{tag} (new)", tag, True)
            for tag in self._owner.collection_tags():
                self._add_checkable_item(tag, tag, tag.casefold() in entered)
        self._update_footer()
        self._apply_filter()

    def _update_footer(self):
        parsed = self._owner.parsed()
        if parsed.is_default:
            self.selection_label.setText(f"Default: {self._owner.default_tag}")
            self.clear_button.setEnabled(False)
        else:
            count = len(parsed.effective_tags)
            self.selection_label.setText(f"{count} selected")
            self.clear_button.setEnabled(bool(self._owner.text().strip()))

    def _apply_filter(self, *_):
        query = self.filter_edit.text().strip()
        listed = [self.list_widget.item(i).data(self.ROLE) for i in range(self.list_widget.count())]
        matches, can_add = filter_popover_tags(
            query, listed, self._owner.collection_tags(), self._owner.default_tag
        )
        visible_set = {tag.casefold() for tag in matches}
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            item.setHidden(item.data(self.ROLE).casefold() not in visible_set)
        was_visible = self.add_button.isVisible()
        if can_add:
            self.add_button.setText(f'Add "{query}"')
            self.add_button.show()
        else:
            self.add_button.hide()
        if self.isVisible() and was_visible != self.add_button.isVisible():
            self._position_for_anchor(self._anchor)

    def _add_filtered_tag(self):
        if not self.add_button.isVisible():
            return
        query = self.filter_edit.text().strip()
        if not query:
            return
        with self._guard_sync():
            self._owner.toggle_tag(query, True)
        self.filter_edit.clear()
        self.refresh()

    def _item_toggled(self, item):
        if self._syncing:
            return
        tag = item.data(self.ROLE)
        checked = item.checkState() == Qt.CheckState.Checked
        with self._guard_sync():
            self._owner.toggle_tag(tag, checked)
        self._update_footer()

    def _clear_all(self):
        with self._guard_sync():
            self._owner.clear()
        self.refresh()


class TagPicker(QWidget):
    """Multi-tag input with per-token autocomplete and a checkable collection-tag popover."""

    changed = pyqtSignal()
    about_to_open = pyqtSignal()

    def __init__(self, parent=None, default_tag=DEFAULT_TAG):
        super().__init__(parent)
        self.default_tag = default_tag
        self._collection_tags = []
        self._popover = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.line_edit = _TagLineEdit(self)
        self.line_edit.setPlaceholderText(default_tag)
        self.browse_button = QToolButton(self)
        self.browse_button.setArrowType(Qt.ArrowType.DownArrow)
        self.browse_button.setToolTip("Choose from collection tags")
        layout.addWidget(self.line_edit, 1)
        layout.addWidget(self.browse_button)
        qconnect(self.line_edit.textChanged, self._emit_changed)
        qconnect(self.browse_button.clicked, self.open_popover)

    def _emit_changed(self, *_):
        if self._popover is not None:
            self._popover.sync_from_owner()
        self.changed.emit()

    def set_collection_tags(self, tags):
        unique = dedupe_tags(sorted((t for t in (tags or ()) if t), key=str.casefold))
        if unique == self._collection_tags:
            return
        self._collection_tags = unique
        if self._popover is not None:
            self._popover.sync_from_owner()
        self.changed.emit()

    def collection_tags(self):
        return list(self._collection_tags)

    def text(self):
        return self.line_edit.text()

    def set_text(self, value):
        self.line_edit.setText(value or "")

    def clear(self):
        self.line_edit.clear()

    def toggle_tag(self, tag, checked):
        self.set_text(toggle_tag_in_text(self.text(), tag, checked, self._collection_tags))

    def parsed(self):
        return parse_tags(self.text(), self._collection_tags, self.default_tag)

    def effective_tags(self):
        return self.parsed().effective_tags

    def open_popover(self):
        self.about_to_open.emit()
        if self._popover is None:
            self._popover = _TagPopover(self)
        self._popover.open_below(self)
