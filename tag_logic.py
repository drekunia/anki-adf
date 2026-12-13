"""Pure multi-tag parsing, validation, status partitioning, and text-editing logic."""
from dataclasses import dataclass

DEFAULT_TAG = "duplicate"


@dataclass(frozen=True)
class ParsedTags:
    effective_tags: list[str]
    new_tags: list[str]
    invalid_tags: list[str]
    is_default: bool

    @property
    def is_valid(self) -> bool:
        return not self.invalid_tags


def _collection_lookup(collection_tags):
    lookup = {}
    for tag in collection_tags or ():
        folded = tag.casefold()
        if folded not in lookup:
            lookup[folded] = tag
    return lookup


def _has_empty_hierarchy_segment(tag):
    return "::" in tag and any(part == "" for part in tag.split("::"))


def parse_tags(raw_text, collection_tags=(), default_tag=DEFAULT_TAG):
    lookup = _collection_lookup(collection_tags)
    tokens = (raw_text or "").split()
    is_default = not tokens
    if is_default:
        canonical = lookup.get(default_tag.casefold(), default_tag)
        new_tags = [] if default_tag.casefold() in lookup else [canonical]
        return ParsedTags([canonical], new_tags, [], True)
    effective, new_tags, invalid, seen, seen_invalid = [], [], [], set(), set()
    for token in tokens:
        if _has_empty_hierarchy_segment(token):
            if token not in seen_invalid:
                seen_invalid.add(token)
                invalid.append(token)
            continue
        folded = token.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        if folded in lookup:
            effective.append(lookup[folded])
        else:
            effective.append(token)
            new_tags.append(token)
    return ParsedTags(effective, new_tags, invalid, False)


def _has_all_tags(note_tags, effective_tags):
    if not effective_tags:
        return False
    folded_note = {tag.casefold() for tag in note_tags}
    return all(tag.casefold() in folded_note for tag in effective_tags)


def note_matches_tag_state(note_tags, effective_tags, state):
    if not state:
        return True
    already = _has_all_tags(note_tags, effective_tags)
    return already if state == "tagged" else not already


def partition_tag_status(note_tags_by_id, effective_tags):
    already, missing = set(), set()
    for nid, tags in note_tags_by_id.items():
        if _has_all_tags(tags, effective_tags):
            already.add(nid)
        else:
            missing.add(nid)
    return already, missing


def merge_note_tags(existing_tags, applied_tags):
    merged, seen = [], set()
    for tag in list(existing_tags) + list(applied_tags):
        folded = tag.casefold()
        if folded not in seen:
            seen.add(folded)
            merged.append(tag)
    return merged


def token_at_cursor(text, cursor):
    text = text or ""
    cursor = max(0, min(int(cursor), len(text)))
    start = cursor
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    end = cursor
    while end < len(text) and not text[end].isspace():
        end += 1
    return start, end, text[start:end]


def replace_token_at_cursor(text, cursor, replacement):
    start, end, _ = token_at_cursor(text, cursor)
    suffix = " " if end == len(text) else ""
    new_text = text[:start] + replacement + suffix + text[end:]
    new_cursor = start + len(replacement) + len(suffix)
    return new_text, new_cursor


def toggle_tag_in_text(text, tag, checked, collection_tags=()):
    lookup = _collection_lookup(collection_tags)
    canonical = lookup.get(tag.casefold(), tag)
    target = canonical.casefold()
    tokens = (text or "").split()
    result, seen, found = [], set(), False
    for existing in tokens:
        folded = existing.casefold()
        if folded == target:
            if not checked or found:
                continue
            found = True
            seen.add(folded)
            result.append(canonical)
        elif folded not in seen:
            seen.add(folded)
            result.append(lookup.get(folded, existing))
    if checked and not found:
        result.append(canonical)
    return " ".join(result)
