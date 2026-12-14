"""Use Browse as the owner of all finder windows and fit dialogs to the screen."""

import aqt
from aqt import mw
from aqt.qt import QComboBox, QCompleter, QGuiApplication, Qt
from .window_fit import DEFAULT_FRAME_MARGINS, fit_window, record_window_state


def make_searchable_combo(combo):
    """Configure an editable QComboBox with case-insensitive substring popup completion."""
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    combo.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    combo.completer().setFilterMode(Qt.MatchFlag.MatchContains)
    combo.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)


def browser_window(browser=None):
    if browser is None or browser is mw:
        browser = aqt.dialogs.open("Browser", mw)
    if browser.isMinimized():
        browser.showNormal()
    browser.raise_()
    browser.activateWindow()
    return browser


def _target_screen(parent, dialog):
    for widget in (parent, dialog):
        if widget is None:
            continue
        handle = widget.windowHandle() if hasattr(widget, 'windowHandle') else None
        if handle is not None and handle.screen() is not None:
            return handle.screen()
        if hasattr(widget, 'screen') and widget.screen() is not None:
            return widget.screen()
    return QGuiApplication.primaryScreen()


def _frame_margins(dialog, parent=None):
    for widget in (dialog, parent):
        if widget is None:
            continue
        frame, client = widget.frameGeometry(), widget.geometry()
        extra_w = frame.width() - client.width()
        extra_h = frame.height() - client.height()
        if extra_w > 0 or extra_h > 0:
            return (max(0, extra_w), max(0, extra_h))
    return DEFAULT_FRAME_MARGINS


def _is_normal_window(dialog):
    return not dialog.isMaximized() and not dialog.isMinimized() and not dialog.isFullScreen()


def prepare_dialog(dialog, parent, desired_size, default_size, minimum_size,
                   maximized=False, allow_minimize=False):
    flags = dialog.windowFlags() | Qt.WindowType.WindowMaximizeButtonHint
    if allow_minimize:
        flags |= Qt.WindowType.WindowMinimizeButtonHint
    dialog.setWindowFlags(flags)

    screen = _target_screen(parent, dialog)
    if screen is not None:
        avail = screen.availableGeometry()
        available_rect = (avail.x(), avail.y(), avail.width(), avail.height())
    else:
        available_rect = (0, 0, max(default_size[0] + DEFAULT_FRAME_MARGINS[0], 1024),
                          max(default_size[1] + DEFAULT_FRAME_MARGINS[1], 768))

    parent_rect = None
    if parent is not None and parent.isVisible():
        rect = parent.frameGeometry()
        if rect.width() > 0 and rect.height() > 0:
            parent_rect = (rect.x(), rect.y(), rect.width(), rect.height())

    fit = fit_window(
        desired_size=desired_size,
        minimum_size=minimum_size,
        available_rect=available_rect,
        frame_margins=_frame_margins(dialog, parent),
        parent_rect=parent_rect,
        default_size=default_size,
    )
    dialog.setMinimumSize(*fit['minimum_size'])
    dialog.resize(*fit['size'])
    dialog.move(*fit['position'])
    dialog._normal_size = fit['size']
    dialog._restore_maximized = bool(maximized)
    if dialog._restore_maximized:
        dialog.setWindowState(dialog.windowState() | Qt.WindowState.WindowMaximized)


def show_dialog(dialog):
    if getattr(dialog, '_restore_maximized', False):
        dialog.showMaximized()
    else:
        dialog.show()


def track_normal_size(dialog):
    if _is_normal_window(dialog) and dialog.width() > 0 and dialog.height() > 0:
        dialog._normal_size = (dialog.width(), dialog.height())


def save_dialog_state(data, dialog, size_key, maximized_key):
    is_maximized = dialog.isMaximized()
    if _is_normal_window(dialog) and dialog.width() > 0 and dialog.height() > 0:
        normal_size = (dialog.width(), dialog.height())
    else:
        normal_rect = dialog.normalGeometry() if is_maximized else None
        if (normal_rect is not None and normal_rect.width() > 0 and normal_rect.height() > 0
                and (normal_rect.width(), normal_rect.height()) != (dialog.width(), dialog.height())):
            normal_size = (normal_rect.width(), normal_rect.height())
        else:
            normal_size = getattr(dialog, '_normal_size', None)
    return record_window_state(
        data,
        size_key=size_key,
        maximized_key=maximized_key,
        normal_size=normal_size,
        is_maximized=is_maximized,
    )
