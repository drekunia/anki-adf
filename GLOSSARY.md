# Advanced Duplicate Finder

An Anki add-on that compares note fields to find duplicate groups and bulk-tag chosen notes safely.

## Language

### Bulk Tagging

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
Checked notes in visible duplicate groups that pass the active match-status, source, and tag-state filters and will receive the **Effective Tags**.
_Avoid_: Selected notes

**Already Tagged**:
A note that already carries every tag in the **Effective Tags**, so applying the bulk action adds nothing to it.
_Avoid_: Tagged, partially tagged

**Missing Tags**:
A note that lacks at least one tag in the **Effective Tags**, so applying the bulk action will add one or more tags to it.
_Avoid_: Untagged
