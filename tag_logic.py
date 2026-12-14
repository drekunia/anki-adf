"""Pure multi-tag parsing, validation, status partitioning, and text-editing logic."""
from dataclasses import dataclass
from enum import Enum

DEFAULT_TAG = "duplicate"


class TagStateFilter(Enum):
    ANY = None
    ALREADY_TAGGED = "already_tagged"
    MISSING_TAGS = "missing_tags"


@dataclass(frozen=True)
class ParsedTags:
    effective_tags: list[str]
    new_tags: list[str]
    invalid_tags: list[str]
    is_default: bool

    @property
    def is_valid(self) -> bool:
        return not self.invalid_tags


def dedupe_tags(tags):
    unique, seen = [], set()
    for tag in tags or ():
        if not tag:
            continue
        folded = tag.casefold()
        if folded not in seen:
            seen.add(folded)
            unique.append(tag)
    return unique


def _collection_lookup(collection_tags):
    return {tag.casefold(): tag for tag in dedupe_tags(collection_tags)}


def _has_empty_hierarchy_segment(tag):
    return "::" in tag and any(part == "" for part in tag.split("::"))


def canonicalize_tags(tags, collection_tags=()):
    lookup = _collection_lookup(collection_tags)
    effective, new_tags = [], []
    for tag in dedupe_tags(tags):
        folded = tag.casefold()
        if folded in lookup:
            effective.append(lookup[folded])
        else:
            effective.append(tag)
            new_tags.append(tag)
    return effective, new_tags


def parse_tags(raw_text, collection_tags=(), default_tag=DEFAULT_TAG):
    tokens = (raw_text or "").split()
    if not tokens:
        effective, new_tags = canonicalize_tags([default_tag], collection_tags)
        return ParsedTags(effective, new_tags, [], True)
    valid_tokens, invalid, seen_invalid = [], [], set()
    for token in tokens:
        if _has_empty_hierarchy_segment(token):
            if token not in seen_invalid:
                seen_invalid.add(token)
                invalid.append(token)
        else:
            valid_tokens.append(token)
    effective, new_tags = canonicalize_tags(valid_tokens, collection_tags)
    return ParsedTags(effective, new_tags, invalid, False)


def _has_all_tags(note_tags, effective_tags):
    if not effective_tags:
        return False
    folded_note = {tag.casefold() for tag in note_tags}
    return all(tag.casefold() in folded_note for tag in effective_tags)


def note_matches_tag_state(note_tags, effective_tags, state):
    if state is None or state == TagStateFilter.ANY:
        return True
    if state == TagStateFilter.ALREADY_TAGGED:
        return _has_all_tags(note_tags, effective_tags)
    if state == TagStateFilter.MISSING_TAGS:
        return not _has_all_tags(note_tags, effective_tags)
    raise ValueError(f"Unsupported tag state filter: {state!r}")


def group_matches_tag_state(note_tags_list, effective_tags, state):
    if state is None or state == TagStateFilter.ANY:
        return True
    return any(note_matches_tag_state(tags, effective_tags, state) for tags in note_tags_list)


def partition_tag_status(note_tags_by_id, effective_tags):
    already, missing = set(), set()
    for nid, tags in note_tags_by_id.items():
        if _has_all_tags(tags, effective_tags):
            already.add(nid)
        else:
            missing.add(nid)
    return already, missing


def merge_note_tags(existing_tags, applied_tags):
    return dedupe_tags(list(existing_tags) + list(applied_tags))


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


def autocomplete_candidates(text, cursor, collection_tags):
    text = text or ""
    start, end, token = token_at_cursor(text, cursor)
    if not token:
        return "", []
    excluded = {tok.casefold() for tok in (text[:start] + " " + text[end:]).split()}
    folded_token = token.casefold()
    matches = [
        tag for tag in collection_tags or ()
        if tag.casefold() not in excluded and folded_token in tag.casefold()
    ]
    return token, matches


def filter_popover_tags(query, listed_tags, collection_tags=(), default_tag=DEFAULT_TAG):
    trimmed = (query or "").strip()
    folded = trimmed.casefold()
    matches, exact_present = [], False
    for tag in listed_tags or ():
        tag_folded = tag.casefold()
        if not folded or folded in tag_folded:
            matches.append(tag)
        if folded and tag_folded == folded:
            exact_present = True
    can_add = bool(trimmed) and not any(ch.isspace() for ch in trimmed) and not exact_present
    if can_add:
        can_add = parse_tags(trimmed, collection_tags, default_tag).is_valid
    return matches, can_add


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
