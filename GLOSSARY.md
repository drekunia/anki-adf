# Advanced Duplicate Finder

An Anki add-on that detects duplicate or overlapping note fields across decks and note types, lets users inspect grouped matches side by side, and supports tagging, ignoring, or deleting duplicates.

## Language

**Source**:
A configured scope (optional note type, optional deck, and field name) from which notes are scanned for overlaps.
_Avoid_: Rule, query, lane

**Match**:
A pairwise overlap between two distinct notes whose scanned fields share a normalized value, classified as an exact match, normalized match, or review mismatch.
_Avoid_: Pair, collision, hit

**Group**:
The set of all **Matches** sharing the same normalized value, together with their participating notes.
_Avoid_: Cluster, bucket, duplicate set

**Resolved group**:
A **Group** whose remaining notes no longer form any **Match**—for example after deleting a note or ignoring an overlap—and which is pruned from the **Result snapshot**.
_Avoid_: Empty group, cleared group

**Ignored overlap**:
A persisted pair of note IDs suppressed from future scans across all shared field values.
_Avoid_: Whitelisted pair, muted match, exception

**Result snapshot**:
The frozen output of a scan presented in the results view; explicit in-view actions (tagging, ignoring, deleting) update it in place, while external collection edits or Anki Undo do not.
_Avoid_: Live results, search view

**Bulk target**:
A checked note in a visible **Group** that passes the active filters, target **Source**, and review-mismatch options, making it eligible for bulk actions.
_Avoid_: Selected note, checked note
