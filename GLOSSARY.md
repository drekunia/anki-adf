# Advanced Duplicate Finder

An Anki Desktop add-on that compares note fields across an Anki profile to detect duplicate or overlapping note fields so users can inspect grouped matches side by side and bulk-tag, move, ignore, or delete duplicates safely.

## Language

### Core & Decks

**Note**:
An Anki data entry consisting of fields, a note type, and tags. The primary unit scanned, grouped, and selected in results.
_Avoid_: Card (when referring to scanned or selected entries)

**Card**:
A reviewable flashcard generated from a **Note** that owns **Deck** membership and review scheduling. One **Note** may have multiple sibling **Cards**, potentially in different **Decks**.

**Deck**:
A normal Anki deck or subdeck (nested with `::`) that holds **Cards** and can serve as a move destination.
_Avoid_: Filtered deck

**Filtered Deck**:
A dynamic Anki deck that temporarily borrows **Cards** from their home **Deck** for study sessions; cannot be used as a move destination.
_Avoid_: Dynamic deck, cram deck

**Source**:
A configured scope (optional note type, optional **Deck**, and field name) from which **Notes** are scanned for overlaps.
_Avoid_: Rule, query, lane

**Match**:
A pairwise overlap between two distinct **Notes** whose scanned fields share a normalized value, classified as an exact match, normalized match, or review mismatch.
_Avoid_: Pair, collision, hit

**Duplicate Group**:
The set of all **Matches** in a scan result sharing the same normalized field value, together with their participating **Notes**.
_Avoid_: Cluster, bucket, duplicate set, Match (when referring to the entire group rather than a pair)

**Resolved group**:
A **Duplicate Group** whose remaining **Notes** no longer form any **Match**—for example after deleting a note or ignoring an overlap—and which is pruned from the **Result snapshot**.
_Avoid_: Empty group, cleared group

**Result snapshot**:
The frozen output of a scan presented in the results view; explicit in-view actions (tagging, moving, ignoring, deleting) update it in place, while external collection edits or Anki Undo do not.
_Avoid_: Live results, search view

**Result Filter**:
A live filter in the Results window that narrows which **Duplicate Groups** are visible and eligible for bulk actions.
_Avoid_: Scan scope, setup filter

### Bulk Tagging & Actions

**Effective Tags**:
The set of tags a bulk-tagging action applies to **Target Notes** — either the user's chosen tags, or the **Default Tag** when the tag input is empty.
_Avoid_: Active tag, current tag, tag string

**Default Tag**:
The fallback tag (`duplicate`) used as the **Effective Tags** when no tags are entered or selected.
_Avoid_: Placeholder tag, fallback tag

**Collection Tag**:
A tag that already exists in the user's Anki collection and defines the canonical casing when matched case-insensitively.
_Avoid_: Existing tag, known tag

**New Tag**:
A tag entered by the user that does not yet exist in the Anki collection and is created when applied.
_Avoid_: Custom tag, ad-hoc tag

**Target Notes**:
Checked **Notes** in visible **Duplicate Groups** that pass the active **Result Filters**, target **Source**, and review-mismatch options, making them eligible for bulk actions (tagging, moving, deleting).
_Avoid_: Selected notes, checked note

**Already Tagged**:
A **Note** that already carries every tag in the **Effective Tags**, so applying the bulk tagging action adds nothing to it.
_Avoid_: Tagged, partially tagged

**Missing Tags**:
A **Note** that lacks at least one tag in the **Effective Tags**, so applying the bulk tagging action will add one or more tags to it.
_Avoid_: Untagged

### Ignoring Overlaps

**Note-pair overlap**:
Two distinct **Notes** in an Anki profile that share a normalized field value, identified symmetrically as a pair regardless of which fields or values match.
_Avoid_: duplicate pair, collision, whitelisted pair, muted match, exception

**Profile session**:
The active period while an Anki profile remains open, ending when the profile closes, switches, or Anki restarts.
_Avoid_: dialog session, window session

**Permanent ignore**:
A suppression of a **Note-pair overlap** that is saved for the current Anki profile and persists across restarts.
_Avoid_: saved ignore, disk ignore

**Session ignore**:
A suppression of a **Note-pair overlap** that lasts only for the current **Profile session** and is never saved to disk.
_Avoid_: temporary ignore, dialog ignore, in-memory ignore
