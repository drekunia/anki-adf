# Advanced Duplicate Finder

An Anki Desktop add-on for finding, reviewing, and managing duplicate notes across an Anki collection.

## Language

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

**Duplicate Group**:
A set of **Notes** in a scan result that share the same normalized field value.
_Avoid_: Match (when referring to the entire group rather than a pair)

**Result Filter**:
A live filter in the Results window that narrows which **Duplicate Groups** are visible and eligible for bulk actions.
_Avoid_: Scan scope, setup filter
