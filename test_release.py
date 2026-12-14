"""Packaging verification tests for build_release.py."""
import ast
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import build_release


class ReleasePackagingTests(unittest.TestCase):
    def test_build_reads_manifest_version_and_packs_exact_root_allowlist(self):
        root = Path(__file__).resolve().parent
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
        expected_version = manifest["human_version"]

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            archive_path = build_release.build(output_dir=out_dir)

            self.assertEqual(archive_path.name, f"advanced-duplicate-finder-{expected_version}.ankiaddon")
            self.assertTrue(archive_path.is_file())

            sha_path = archive_path.with_suffix(archive_path.suffix + ".sha256")
            self.assertTrue(sha_path.is_file())
            expected_digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
            self.assertEqual(sha_path.read_text(encoding="utf-8"), f"{expected_digest}  {archive_path.name}\n")

            with zipfile.ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                names = archive.namelist()
                self.assertEqual(set(names), set(build_release.ALLOWLIST_FILES))
                self.assertEqual(len(names), len(set(names)))
                self.assertIn("__init__.py", names)
                self.assertIn("manifest.json", names)
                # Every entry lives directly at the ZIP root (no nested repo folder, no backslashes).
                for name in names:
                    self.assertNotIn("\\", name)
                    self.assertNotIn("/", name)

                packaged_manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                self.assertEqual(packaged_manifest["human_version"], expected_version)
                self.assertEqual(packaged_manifest["package"], "anki-adf")

                packaged_readme = archive.read("README.md").decode("utf-8")
                self.assertNotIn("## Development and testing", packaged_readme)
                self.assertIn("## Source and license", packaged_readme)

    def test_build_rejects_version_mismatch_with_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "human_version"):
                build_release.build(version="9.9.9", output_dir=Path(tmp))

    def test_build_rejects_personal_settings_in_config_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / "__init__.py").write_text("# runtime\n", encoding="utf-8")
            (repo / "manifest.json").write_text(
                json.dumps({"package": "anki-adf", "name": "Test", "human_version": "0.2.0"}),
                encoding="utf-8",
            )
            (repo / "config.json").write_text(
                json.dumps({"last": {"mode": "all"}, "presets": {}, "mining_warning": False}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "shared defaults"):
                build_release.build(
                    root=repo,
                    output_dir=Path(tmp) / "dist",
                    allowlist_files=("__init__.py", "manifest.json", "config.json"),
                    allowlist_dirs=(),
                )

    def test_allowlist_dirs_filters_bytecode_state_and_non_runtime_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / "__init__.py").write_text("from .subpkg import helper\n", encoding="utf-8")
            (repo / "manifest.json").write_text(
                json.dumps({"package": "anki-adf", "name": "Test", "human_version": "0.2.0"}),
                encoding="utf-8",
            )
            (repo / "config.json").write_text(
                json.dumps({"last": {}, "presets": {}, "mining_warning": False}),
                encoding="utf-8",
            )
            # Non-allowlisted repo-root artifacts and directories must never enter the archive.
            (repo / "meta.json").write_text('{"config": {"last": {"secret": 1}}}\n', encoding="utf-8")
            (repo / "test_extra.py").write_text("assert True\n", encoding="utf-8")
            (repo / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
            (repo / "user_files").mkdir()
            (repo / "user_files" / "state.json").write_text("{}\n", encoding="utf-8")
            (repo / "docs").mkdir()
            (repo / "docs" / "notes.md").write_text("docs\n", encoding="utf-8")
            (repo / ".qa").mkdir()
            (repo / ".qa" / "smoke.py").write_text("pass\n", encoding="utf-8")

            # Allowlisted runtime directory with mix of valid runtime files and forbidden/non-runtime files.
            subpkg = repo / "subpkg"
            (subpkg / "ui").mkdir(parents=True)
            (subpkg / "__pycache__").mkdir()
            (subpkg / "user_files").mkdir()
            (subpkg / "__init__.py").write_text("", encoding="utf-8")
            (subpkg / "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
            (subpkg / "ui" / "style.css").write_text("body {}\n", encoding="utf-8")
            (subpkg / "__pycache__" / "helper.cpython-313.pyc").write_bytes(b"pyc")
            (subpkg / "stale.pyc").write_bytes(b"pyc")
            (subpkg / "opt.pyo").write_bytes(b"pyo")
            (subpkg / "meta.json").write_text("{}\n", encoding="utf-8")
            (subpkg / "user_files" / "cache.json").write_text("{}\n", encoding="utf-8")
            (subpkg / "README.txt").write_text("not a runtime asset\n", encoding="utf-8")

            archive_path = build_release.build(
                root=repo,
                output_dir=Path(tmp) / "dist",
                allowlist_files=("__init__.py", "manifest.json", "config.json"),
                allowlist_dirs=("subpkg",),
            )
            with zipfile.ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                names = set(archive.namelist())

            self.assertEqual(
                names,
                {
                    "__init__.py",
                    "manifest.json",
                    "config.json",
                    "subpkg/__init__.py",
                    "subpkg/helper.py",
                    "subpkg/ui/style.css",
                },
            )
            for name in names:
                self.assertNotIn("\\", name)
                self.assertNotIn("__pycache__", name)
                self.assertFalse(name.endswith((".pyc", ".pyo")))
                self.assertNotIn("meta.json", name)
                self.assertNotIn("user_files", name)

    def test_runtime_import_graph_from_entrypoint_is_fully_allowlisted(self):
        root = Path(__file__).resolve().parent
        allowlisted = set(build_release.collect_allowlisted_files(root))

        # Walk every relative import reachable from __init__.py and confirm it is packaged.
        visited = set()
        queue = ["__init__.py"]
        while queue:
            rel = queue.pop()
            if rel in visited:
                continue
            visited.add(rel)
            self.assertIn(rel, allowlisted, f"Reachable runtime module {rel} is missing from allowlist")
            tree = ast.parse((root / rel).read_text(encoding="utf-8-sig"), filename=rel)
            pkg_parts = Path(rel).parts[:-1]
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or node.level == 0:
                    continue
                base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                candidates = []
                if node.module:
                    mod_parts = (*base, *node.module.split("."))
                    candidates.append(Path(*mod_parts).with_suffix(".py").as_posix())
                    candidates.append(Path(*mod_parts, "__init__.py").as_posix())
                else:
                    for alias in node.names:
                        mod_parts = (*base, alias.name)
                        candidates.append(Path(*mod_parts).with_suffix(".py").as_posix())
                        candidates.append(Path(*mod_parts, "__init__.py").as_posix())
                found = [c for c in candidates if (root / c).is_file()]
                if found:
                    queue.extend(found)

        # Every allowlisted Python module should also be reachable from __init__.py (no dead modules).
        self.assertEqual(visited, {n for n in allowlisted if n.endswith(".py")})

        # Ensure dev/test/meta files are never allowlisted.
        forbidden = {
            "AGENTS.md", "GLOSSARY.md", "CHANGELOG.md", "build_release.py",
            "meta.json", ".gitignore", "test_release.py", "test_scanning.py",
        }
        self.assertTrue(allowlisted.isdisjoint(forbidden), allowlisted & forbidden)
        for name in allowlisted:
            self.assertFalse(name.startswith((".qa/", "docs/", "dist/", "user_files/")), name)
            self.assertFalse(name.startswith("test_"), name)


if __name__ == "__main__":
    unittest.main()
