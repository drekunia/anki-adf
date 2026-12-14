"""Pure-Python management for permanent and session-only note-pair overlaps."""


def normalize_pair(pair):
    left, right = pair
    return (left, right) if left <= right else (right, left)


def normalize_pairs(pairs):
    return {normalize_pair(pair) for pair in (pairs or ())}


def match_pair(match):
    return normalize_pair((match["left_note_id"], match["right_note_id"]))


def extract_checked_pairs(checked_groups):
    """Return normalized note-pair overlaps where both endpoints are checked."""
    return {
        match_pair(match)
        for group, checked in checked_groups
        for match in group["matches"]
        if match["left_note_id"] in checked and match["right_note_id"] in checked
    }


def filter_matches(matches, ignored_pairs):
    """Return matches whose note-pair overlap is not in ignored_pairs."""
    ignored = normalize_pairs(ignored_pairs)
    if not ignored:
        return list(matches)
    return [match for match in matches if match_pair(match) not in ignored]


def recompute_overlap(matches, metadata, statistics):
    """Compute per-source matched counts and percentages from active matches."""
    affected = {match[f"{side}_note_id"] for match in matches for side in ("left", "right")}
    overlap = []
    for index, stat in enumerate(statistics or ()):
        total = stat["notes"]
        matched = sum(index in metadata.get(nid, {}).get("sources", ()) for nid in affected)
        overlap.append({"notes": total, "matched": matched,
                        "percent": 100 * matched / total if total else 0})
    return overlap


def partition_restored_pairs(restored_pairs, raw_matches):
    """Split restored pairs into those present in raw_matches vs. excluded before the scan."""
    restored = normalize_pairs(restored_pairs)
    snapshot_pairs = {match_pair(match) for match in raw_matches}
    in_snapshot = restored & snapshot_pairs
    return in_snapshot, restored - in_snapshot


class IgnoreState:
    """Tracks profile-session ignores alongside injectable permanent ignore storage."""

    def __init__(self, load_permanent=None, save_permanent=None):
        self._load_permanent = load_permanent or (lambda: [])
        self._save_permanent = save_permanent or (lambda pairs: None)
        self._session = set()
        self._undo_stack = []
        self._listeners = []

    def subscribe(self, callback):
        if callback not in self._listeners:
            self._listeners.append(callback)

    def unsubscribe(self, callback):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify(self):
        for callback in list(self._listeners):
            callback()

    def _permanent_set(self):
        return normalize_pairs(self._load_permanent())

    def permanent_pairs(self):
        return [list(pair) for pair in sorted(self._permanent_set())]

    def session_pairs(self):
        return [list(pair) for pair in sorted(self._session)]

    def effective_pairs(self):
        return self._permanent_set() | self._session

    def permanent_count(self):
        return len(self._permanent_set())

    def session_count(self):
        return len(self._session)

    def can_undo_session(self):
        return bool(self._undo_stack)

    def ignore_session(self, pairs):
        existing = self.effective_pairs()
        added = normalize_pairs(pairs) - existing
        if added:
            self._session.update(added)
            self._undo_stack.append(set(added))
            self._notify()
        return added

    def ignore_permanent(self, pairs):
        normalized = normalize_pairs(pairs)
        saved = self._permanent_set()
        added = normalized - saved
        if added:
            saved.update(added)
            self._save_permanent([list(pair) for pair in sorted(saved)])
        promoted = normalized & self._session
        if promoted:
            self._session.difference_update(promoted)
            self._undo_stack = [frame - promoted for frame in self._undo_stack if frame - promoted]
        if added or promoted:
            self._notify()
        return added

    def undo_last_session(self):
        if not self._undo_stack:
            return set()
        restored = self._undo_stack.pop() & self._session
        self._session.difference_update(restored)
        if restored:
            self._notify()
        return restored

    def clear_session(self):
        cleared = set(self._session)
        self._session.clear()
        self._undo_stack.clear()
        if cleared:
            self._notify()
        return cleared

    def clear_permanent(self):
        count = len(self._permanent_set())
        if count:
            self._save_permanent([])
            self._notify()
        return count

    def reset_profile_session(self):
        had_session = bool(self._session or self._undo_stack)
        self._session.clear()
        self._undo_stack.clear()
        if had_session:
            self._notify()

    def apply_to_snapshot(self, raw_matches, metadata, statistics):
        active = filter_matches(raw_matches, self.effective_pairs())
        return active, recompute_overlap(active, metadata, statistics)
