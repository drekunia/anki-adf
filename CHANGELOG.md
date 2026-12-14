# Changelog

All notable changes to Advanced Duplicate Finder are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-14

### Added
- **Direct note deletion from Results** (#15): Delete single notes from the Left/Right comparison pane buttons, note-table context menu, or `Delete` key, or delete eligible Target Notes in bulk from **Bulk actions**. Prompts inspect Anki live for note/card/review-history counts, warn when bulk deletion would remove all copies in one or more Duplicate Groups, default confirmation to **No**, run through Anki's undoable collection operation, and prune deleted notes and Resolved groups from the Result snapshot in place.
- **Bulk move to deck from Results** (#10): Move all sibling cards of eligible Target Notes to an existing normal deck or create a new deck/subdeck (`Parent::Child`) in a single undoable Anki operation. Excludes filtered decks as move destinations, inspects Anki live to skip already-in-deck cards and externally deleted notes, flags cards being pulled out of filtered decks, and refreshes deck columns and detail panes in place.
- **Session-only ignore for selected overlaps** (#5): Added **Ignore for this session** alongside **Ignore permanently…** under **Ignore selected overlaps**, plus LIFO **Undo last session ignore**, **Clear session ignores**, and independent session/permanent reset controls in the setup window. Session ignores stay in memory only and reset automatically when closing or switching Anki profiles.
- **Multi-tag autocomplete picker** (#3): Replaced the plain tag input in Results with a pure-Qt multi-tag picker backed by `mw.col.tags.all()`, offering case-insensitive substring autocomplete, a checkable multi-select popover with inline add, canonical tag casing, live tag-list refresh on collection changes/sync, and multi-tag bulk tagging and tag-state filtering.
- **Screen-aware window fit and maximize support** (#2): Both setup and results dialogs now clamp to the available screen geometry with frame margins, provide maximize support (and minimize on Results), keep setup controls scrollable with **Find duplicates** pinned, and persist normal window size, maximized state, and proportional splitter layout across resizes.
- **Strict allowlist release packaging and verification**: Added `human_version`, `homepage`, and `min_point_version` (`231000`) to `manifest.json`, expanded `build_release.py` to support explicit file and directory allowlists with bytecode/state filtering and version validation, and added `test_release.py` verifying archive contents and the runtime import graph.

### Fixed
- **Source A scope in cross-source "compare against collection" scans** (#1): Restricted Source A strictly to the Browse-selected notes when comparing selected notes against the collection in Two fields mode, preventing unselected notes matching Source A's filters from producing spurious matches.
- **Cross-feature integration polish**: Preserved the `"All duplicates from this scan have been resolved."` heading across subsequent ignore-state notifications, kept the shared targeted-note count visible when tag input is invalid, unified singular/plural action button labels, and consolidated duplicated overlap/combo/inspection helpers.

## [0.1.0] - 2026-10-30

### Added
- Initial release of Advanced Duplicate Finder for Anki Desktop: configurable multi-source and two-field duplicate scans across collection, decks, or selected notes; Japanese spelling/reading mismatch detection; grouped side-by-side results inspector with Browse navigation; undoable bulk tagging; permanent note-pair ignores; CSV export; saved presets, recent scan history, and post-Add duplicate warnings.
