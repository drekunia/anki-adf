# Pure Qt Tag Picker Instead of `aqt.tagedit.TagEdit`

`ResultsDialog` needs multi-tag bulk entry with substring (`MatchContains`) autocomplete, a checkable multi-select popover from `mw.col.tags.all()`, and effortless entry of brand-new tags. We decided to build a small, self-contained widget using only `aqt.qt` primitives rather than reusing Anki's `aqt.tagedit.TagEdit`.

## Considered Options

- **Reuse `aqt.tagedit.TagEdit`**: Rejected because it is prefix-only, lacks a checkable multi-select popover, couples directly to `mw.col`, is legacy in modern Anki (whose note editor moved to a webview), and is not available in our headless `.qa/qt_smoke.py` harness.
- **Pure `aqt.qt` widget (`QLineEdit` + per-token `QCompleter` + checkable popover)**: Chosen because it stays consistent with `CheckerDialog`'s `MatchContains` search behavior, respects native dark/light Qt themes without custom QSS, remains decoupled from `mw.col` (taking a tag list), and runs identically in `.qa/qt_smoke.py` and across PyQt6 Anki versions.
