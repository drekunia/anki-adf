# Advanced Duplicate Finder

Compare note fields across Anki decks and note types, inspect matches side by
side, and tag, move, ignore, or delete the duplicates you choose.

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/search.png" alt="Search settings">
    </td>
    <td width="50%">
      <img src="docs/screenshots/results.png" alt="Duplicate results">
    </td>
  </tr>
  <tr>
    <td align="center">Search settings</td>
    <td align="center">Duplicate results</td>
  </tr>
</table>

Scans are read-only. Tagging, moving, and deleting notes are explicit, confirmed actions that support Anki's Undo.

## Install and open

Requires **Anki 23.10+**.

- **From a release package**: double-click the `.ankiaddon` file, or open
  **Tools → Add-ons → Install from file…** in Anki and select it.
- **From source**: copy the project into `addons21/anki-adf/`, with
  `__init__.py` directly inside that folder (locate add-on folders through
  **Tools → Add-ons → View Files**).

Restart Anki after installing or updating.

Open **Browse → Notes → Advanced Duplicate Finder**, or choose **Advanced
Duplicate Finder** from the main **Tools** menu. Both open the finder attached
to Browse.

## Run your first search

A fresh setup starts with **All combinations** and **one field row**.

1. Choose a **search scope**.
2. Choose a **comparison mode**.
3. For each source, choose a **note type**, an optional **deck**, and a **field**.
4. Click **Find duplicates**.

Field dropdowns support typing and suggestions. Each source shows matching note,
non-empty value and unique value counts. Hover over the counts for sample values.

### Search scope

| Scope | What it compares |
| --- | --- |
| Entire collection | Notes from the whole collection. |
| Selected decks | Notes from any checked deck, including subdecks. |
| Selected notes — compare with each other | Only notes selected in Browse. |
| Selected notes — compare against collection | Selected notes against existing notes, including matches within the selection. |

**Source filters narrow the global scope.** A note must satisfy both. Multiple
cards from the same note count as one note.

### Comparison mode

| Mode | Behavior |
| --- | --- |
| All combinations | Compare every chosen source, including duplicates within one source. Use **Add field** for more sources. |
| Two fields | Compare **Source A** against **Source B**, using exactly two rows. |

Sources can use the same field name. Empty values are ignored, and a note is
never compared with itself.

### Example: selected Kiku notes against Kaishi

| Setting | Choose |
| --- | --- |
| Scope | Selected notes — compare against collection |
| Mode | Two fields |
| Source A | Kiku → Expression |
| Source B | Kaishi → Word |

Optionally choose a deck for each source. In **Two fields** mode with *Selected
notes — compare against collection*, **Source A** only scans the selected notes,
which must also pass Source A's filters to participate.

## Read the results

A **group** contains notes sharing one matching value. For example, a Kiku note
and a Kaishi note containing `食べる` form one group with two notes.

- **Click a group** to show its notes in Browse and fill the inspector.
- **Click a note row** to show that individual note in Browse.
- Use the two detail panes to compare readings, definitions, sentences and other
  fields. Their dropdowns let you choose any two notes from the group.
- Use filters or sorting to narrow the results. **Minimum notes: 3**, for example,
  hides groups containing only two notes.
- **Search again…** closes the old results and reopens their search settings.
  Cancel leaves the old results closed.

Results are a snapshot. In-view actions (tagging, moving, ignoring, deleting) update the
results in place; search again after external edits or an Anki Undo. Window
sizes, maximized state and pane proportions are remembered and fit to the
available screen.

### Match statuses

| Status | Meaning |
| --- | --- |
| Exact text match | The raw field text is identical; meaning is not verified. |
| Normalized match | Different raw text becomes equal after normalization. |
| Reading mismatch | Equal expressions have different known readings. |
| Spelling mismatch | Equal readings have different known spellings. |
| Missing reading | A reading is missing from either expression note. |

Japanese spelling/reading checks recognize `Expression`, `ExpressionReading`,
`Word` and `WordReading`. Other field names receive text comparisons. Reading or
spelling mismatches take priority over formatting differences.

## Select, tag, move, and delete notes

1. Check a group to select all its notes, or check individual notes in the note
   table. **Select visible groups** checks all currently displayed groups.
2. Enter one or more space-separated tags with autocomplete from your collection
   tags, click **▾** to multi-select collection tags (or add a brand-new tag),
   or leave the field empty to use **`duplicate`**. The dimmed placeholder shows
   this default.
3. Choose a **Target**: all sources or a particular source.
4. Enable any review categories you want to include, then click **Tag N notes**,
   **Move N notes**, or **Delete N notes…**.

Reading mismatches, spelling mismatches and missing readings are excluded from
bulk tagging, bulk moving, and bulk deletion unless explicitly included.
Unavailable inclusion options are disabled.

The summary shows checked notes, eligible targets, and counts of notes needing
tags vs. already having all selected tags. Tagging confirmation rereads current
tags and lists any brand-new tags that will be created. Existing tags are
preserved; tags are not added twice. Tags apply to the whole note and all its
cards in a single undoable Anki operation.

**Only checked notes in visible groups qualify.** Status and note-type filters
also restrict eligible pairs. Tag-state filters use the tags entered above
(**already-tagged** means having all selected tags; **missing tags** means
lacking at least one) and restrict eligible notes while retaining groups for
context.

### Move notes to another deck

1. Select notes/groups and set **Target** and filters as above.
2. Choose an existing normal deck from **Deck** or type a new deck or subdeck
   path (`Parent::Child`), then click **Move N notes** (available even if the
   tag field is empty or invalid).

Filtered decks are excluded as move destinations, including creating a subdeck
under a filtered deck. Before prompting, Anki is inspected live so cards already
in the destination deck and notes already deleted externally are skipped, and
cards currently in a filtered deck are flagged as being removed from it.

All sibling cards of each targeted note move together (creating any missing
deck or subdeck in the same single undoable Anki operation, `Ctrl+Z` restores
them), and deck columns and detail panes update in place in the results
snapshot. Search again to refresh after external edits or an Anki Undo.

### Delete notes from results

You can delete notes directly in any results dialog (including post-add warnings):

- **Single note**: click **Delete note…** beside the Left or Right note dropdown,
  right-click a row in the note table and choose **Delete note…**, or select a
  row in the note table and press `Delete` (pressing `Delete` on the group tree
  does nothing).
- **Bulk delete**: select notes/groups, set **Target** and filters, and click
  **Delete N notes…** in **Bulk actions** (available even if the tag field is
  empty or invalid).

Every deletion checks Anki live before prompting and defaults confirmation to
**No**, showing the live note count, total card count, and how many cards have
review history. If bulk deletion would remove all copies from one or more groups,
the confirmation displays a warning with that group count. Notes already deleted
externally are pruned from the results without error.

Deleting a note removes all of its cards and review history through Anki's
undoable collection operation (`Ctrl+Z` in Anki restores them) and immediately
prunes deleted notes and resolved groups from the open results snapshot. If you
undo a deletion in Anki, click **Search again…** to refresh the results.

### Ignore intentional overlaps

Use **Ignore selected overlaps** when you want to suppress two notes sharing the
same value. Check both notes, or their whole group, then choose an option from
the menu:

- **Ignore for this session** hides the selected note-pair overlaps immediately
  for the current Anki profile session. Session ignores are kept in memory only,
  never written to disk, and clear automatically when you switch profiles or
  restart Anki.
- **Ignore permanently…** saves the note pairs for the current profile after
  confirmation so they stay suppressed across restarts.

Both modes use the same symmetric note-pair key and suppress those pairs across
all shared values in future scans, post-Add mining warnings, and CSV exports.
Other pairs with the same value can still appear, and notes and tags remain
unchanged.

To reverse session ignores mid-session, open **Ignore selected overlaps** and
choose **Undo last session ignore** or **Clear session ignores**. Overlaps
ignored in the current results window reappear immediately; rerun the scan to
see overlaps that were already excluded before that scan ran.

Use **Reset ignored overlaps** in the setup window to clear session ignores or
permanent ignores independently.

### Export CSV

**Export CSV…** saves all non-ignored pair comparisons, regardless of filters or
checks. A ten-note group can produce 45 CSV rows. Export confirmation appears
inside the results window.

Source overlap statistics show matched/scanned note counts and percentages for
each source.

## Save and repeat searches

- **Save** updates the selected preset, or names a new one for a custom search.
- The **⋯** menu offers Save as new, Update, Rename, Delete and Set as default.
- **Modified** marks unsaved changes to a preset.
- Reopening uses the default preset, if set; otherwise it restores the last setup.
- **Recent scans** keeps up to 20 distinct comparisons for the current profile.
  Repeating one updates its summary and moves it to the top.
- **Load settings to rerun** restores settings, not old results. Selected-note
  searches use the current Browser selection. Different selections have separate
  history entries.

## Matching options

**Text normalization** options are independent and enabled by default:

| Option | Behavior |
| --- | --- |
| Normalize Unicode | Uses NFC and removes zero-width spaces/BOM. Does not perform NFKC compatibility folding. |
| Ignore HTML and ruby | Compares visible text, ignoring markup, ruby readings, scripts and styles. |
| Normalize whitespace | Trims outer whitespace and collapses internal whitespace to one space. |

**Note filtering** has separate options for suspended and buried cards. Each
excludes the entire note if **any** sibling card meets the condition, even when
another sibling is active.

## Automatic checks while adding notes

Enable **Warn after adding a note** and choose a saved preset or **Use last
comparison**. New notes saved through Anki's Add window are checked against that
configuration. If matches are found, the results open and identify the preset.

The check runs **after saving** and does not prevent adding. The new note must
pass the configured source filters. Imports and external APIs do not trigger it.

The first check builds a value index; later additions check relevant matches.
Collection changes invalidate the cache. Large duplicate groups can still be
expensive during full scans because they generate many note pairs. Scans run in
the background and support cancellation; an active backend query finishes first.

## Reset the add-on

Settings, presets, history, permanently ignored pairs and window sizes are
stored in the `"config"` property of **`meta.json`**.

1. Locate the add-on using **Tools → Add-ons → View Files**.
2. Close Anki completely and back up `meta.json`.
3. Remove its entire `"config"` property, keeping the other properties and valid JSON.
4. Reopen Anki.

This resets the add-on's local state. Notes, tags, and deck changes already
applied are unchanged. `config.json` contains shared defaults; it is not the
file to clear.

## Development and testing

Run the portable regression suite from the add-on folder:

```powershell
python -B -m unittest discover -s . -v
```

See [Local QA](.qa/README.md) for Qt interaction checks and tests using a fresh
synthetic Anki collection. These checks do not open the user's collection.

Keep `config.json`, `manifest.json`, runtime modules and test sources in version
control. `.gitignore` excludes personal Anki state, Python caches, local reports,
packages and generated QA outputs. It keeps the `.qa` scripts and documentation.

Build a clean upload package (reads `human_version` from `manifest.json` and
packs only the explicit runtime allowlist into `dist/`):

```powershell
python -B build_release.py
```

See [CHANGELOG.md](CHANGELOG.md) for release history.

## License

GNU Affero General Public License v3.0. See [LICENSE](LICENSE).
