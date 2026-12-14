"""Build a clean Anki upload archive using an explicit runtime allowlist."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

# Single source of truth for everything packaged into the .ankiaddon ZIP root.
ALLOWLIST_FILES = (
    "__init__.py",
    "browser_window.py",
    "config_model.py",
    "deck_move.py",
    "duplicate_core.py",
    "ignore_state.py",
    "live_index.py",
    "preferences.py",
    "results_ui.py",
    "scan_history.py",
    "scan_service.py",
    "tag_logic.py",
    "tag_picker.py",
    "window_fit.py",
    "config.json",
    "manifest.json",
    "LICENSE",
    "README.md",
)
ALLOWLIST_DIRS = ()
RUNTIME_DIR_EXTENSIONS = frozenset({".py", ".json", ".css", ".html", ".js", ".svg", ".png"})
FORBIDDEN_DIR_NAMES = frozenset({"__pycache__", "user_files"})
FORBIDDEN_FILE_NAMES = frozenset({"meta.json"})
FORBIDDEN_SUFFIXES = frozenset({".pyc", ".pyo"})

# Backwards-compatible alias.
FILES = ALLOWLIST_FILES

VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?")


def collect_allowlisted_files(root, allowlist_files=ALLOWLIST_FILES, allowlist_dirs=ALLOWLIST_DIRS):
    """Return relative POSIX paths for all allowlisted root files and directory runtime files."""
    root_path = Path(root).resolve()
    entries = []
    seen = set()

    for name in allowlist_files:
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"Invalid allowlist file path: {name}")
        target = root_path / rel
        if not target.is_file():
            raise FileNotFoundError(name)
        posix = rel.as_posix()
        if posix not in seen:
            seen.add(posix)
            entries.append(posix)

    for dir_name in allowlist_dirs:
        rel_dir = Path(dir_name)
        if rel_dir.is_absolute() or ".." in rel_dir.parts:
            raise ValueError(f"Invalid allowlist directory path: {dir_name}")
        base = root_path / rel_dir
        if not base.is_dir():
            raise FileNotFoundError(dir_name)
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root_path)
            parts_lower = {part.lower() for part in rel.parts[:-1]}
            if parts_lower & FORBIDDEN_DIR_NAMES:
                continue
            if path.name.lower() in FORBIDDEN_FILE_NAMES:
                continue
            if path.suffix.lower() in FORBIDDEN_SUFFIXES:
                continue
            if path.suffix.lower() not in RUNTIME_DIR_EXTENSIONS:
                continue
            posix = rel.as_posix()
            if posix not in seen:
                seen.add(posix)
                entries.append(posix)

    return entries


def build(version=None, *, root=None, output_dir=None,
          allowlist_files=ALLOWLIST_FILES, allowlist_dirs=ALLOWLIST_DIRS):
    root_path = Path(root).resolve() if root is not None else Path(__file__).resolve().parent
    manifest_path = root_path / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if not manifest.get("package") or not manifest.get("name"):
        raise ValueError("manifest.json needs package and name")
    manifest_version = manifest.get("human_version")
    if not manifest_version:
        raise ValueError("manifest.json needs human_version")
    if version is None:
        version = manifest_version
    elif version != manifest_version:
        raise ValueError(
            f"Requested version {version!r} does not match manifest.json human_version {manifest_version!r}"
        )
    if not VERSION_RE.fullmatch(version):
        raise ValueError("Use a release version such as 0.2.0")

    entries = collect_allowlisted_files(
        root_path, allowlist_files=allowlist_files, allowlist_dirs=allowlist_dirs
    )
    if "__init__.py" not in entries or "manifest.json" not in entries:
        raise ValueError("Allowlist must include __init__.py and manifest.json at the archive root")

    for name in entries:
        if name.endswith(".py"):
            compile((root_path / name).read_text(encoding="utf-8-sig"), name, "exec")

    if "config.json" in entries:
        defaults = json.loads((root_path / "config.json").read_text(encoding="utf-8-sig"))
        if defaults.get("last") or defaults.get("presets") or defaults.get("profiles"):
            raise ValueError("config.json must contain shared defaults, not personal settings")

    dest_dir = Path(output_dir).resolve() if output_dir is not None else root_path / "dist"
    dest_dir.mkdir(parents=True, exist_ok=True)
    output = dest_dir / f"advanced-duplicate-finder-{version}.ankiaddon"

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in entries:
            data = (root_path / name).read_bytes()
            if name == "README.md":
                # The installed package has user documentation, not developer-only links.
                text = data.decode("utf-8-sig").split("## Development and testing", 1)[0]
                text += ("## Source and license\n\n"
                         "[Source code and complete documentation](https://github.com/drekunia/anki-adf).\n\n"
                         "GNU Affero General Public License v3.0. See [LICENSE](LICENSE).\n")
                data = text.encode("utf-8")
            archive.writestr(name, data)

    with zipfile.ZipFile(output) as archive:
        if set(archive.namelist()) != set(entries) or archive.testzip():
            raise ValueError("Release archive verification failed")

    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(f"{digest}  {output.name}\n", encoding="utf-8")
    print(f"Built {output} ({output.stat().st_size:,} bytes, {len(entries)} files)")
    print(f"SHA-256: {digest}")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=None, help="Release version (defaults to manifest.json human_version)")
    build(parser.parse_args().version)
