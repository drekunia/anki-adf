"""Local preferences; note-pair decisions and history belong to one profile."""
from aqt import mw
from .ignore_state import IgnoreState
from .scan_history import unique_history


def settings():
    return mw.addonManager.getConfig(__name__) or {}


def save_settings(data):
    mw.addonManager.writeConfig(__name__, data)


def profile_settings():
    return settings().get("profiles", {}).get(mw.pm.name, {})


def save_profile(data):
    config = settings()
    config.setdefault("profiles", {})[mw.pm.name] = data
    save_settings(config)


def _load_permanent_ignored():
    return profile_settings().get("ignored_pairs", [])


def _save_permanent_ignored(pairs):
    data = profile_settings()
    data["ignored_pairs"] = pairs
    save_profile(data)


ignore_state = IgnoreState(
    load_permanent=_load_permanent_ignored,
    save_permanent=_save_permanent_ignored,
)


def ignored_pairs():
    return ignore_state.permanent_pairs()


def ignore_pairs(pairs):
    return ignore_state.ignore_permanent(pairs)


def clear_ignored():
    return ignore_state.clear_permanent()


def recent_scans():
    data = profile_settings()
    old = data.get('history', [])
    history = unique_history(old)
    if history != old:
        data['history'] = history
        save_profile(data)
    return history


def save_recent_scan(entry):
    data = profile_settings()
    data['history'] = unique_history(data.get('history', []), newest=entry)
    save_profile(data)
