import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch


REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_PY = REPO_ROOT / "mcp-autocad" / "server.py"


def _load_server_namespace(agente_root: Path) -> Dict[str, Any]:
    server_code = SERVER_PY.read_text(encoding="utf-8")
    helpers_match = re.search(
        r"def get_allowed_lisp_roots.*?(?=@mcp\.tool)",
        server_code,
        re.DOTALL,
    )
    if not helpers_match:
        raise RuntimeError("Could not extract helper functions from server.py")
    body = helpers_match.group(0)

    ns: Dict[str, Any] = {
        "os": os,
        "re": re,
        "sys": sys,
        "stat": stat,
        "shutil": shutil,
        "subprocess": subprocess,
        "logging": MagicMock(),
        "time": __import__("time"),
        "threading": __import__("threading"),
        "tempfile": tempfile,
        "csv": __import__("csv"),
        "html": __import__("html"),
        "math": __import__("math"),
        "Path": Path,
        "List": List,
        "Tuple": Tuple,
        "Dict": Dict,
        "Any": Any,
        "Optional": Optional,
        "AGENTE_ROOT": agente_root,
        "TEMP_DIR": agente_root / "mcp-autocad" / "temp",
        "LOG_DIR": agente_root / "mcp-autocad" / "logs",
        "SKILLS_ROOT": agente_root / ".agents" / "skills",
        "LISP_LIB_ROOT": agente_root / "lisp-library",
        "LAST_GIT_SYNC_STATUS": "OK",
        "FastMCP": MagicMock(),
    }
    ns["TEMP_DIR"].mkdir(parents=True, exist_ok=True)
    ns["LOG_DIR"].mkdir(parents=True, exist_ok=True)
    ns["SKILLS_ROOT"].mkdir(parents=True, exist_ok=True)
    ns["LISP_LIB_ROOT"].mkdir(parents=True, exist_ok=True)

    exec(compile(body, str(SERVER_PY), "exec"), ns)
    return ns


class TestServerSyncAndLoads(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.agente_root = self.root / "agent_repo"
        self.fake_home = self.root / "fake_home"
        self.fake_home.mkdir(parents=True, exist_ok=True)
        self.ns = _load_server_namespace(self.agente_root)
        self.env_patch = patch.dict(os.environ, {"ACAD_EXTRA_LISP_DIRS": "", "ACAD_MCP_DEV_NO_INSTALL": ""}, clear=False)
        self.env_patch.start()
        self.home_patch = patch.object(Path, "home", return_value=self.fake_home)
        self.home_patch.start()

    def tearDown(self) -> None:
        self.home_patch.stop()
        self.env_patch.stop()
        self._tmp.cleanup()

    def _make_skill(self, base: Path, slug: str, content: str, extra_ref: Optional[str] = None) -> Path:
        skill_dir = base / slug
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        if extra_ref:
            ref_dir = skill_dir / "references"
            ref_dir.mkdir(exist_ok=True)
            (ref_dir / "doc.md").write_text(extra_ref, encoding="utf-8")
        return skill_dir

    # --- Suite 1: sync_skill_to_global_ides ---

    def test_sync_creates_junctions_in_gemini_and_codex(self) -> None:
        skill_dir = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill", "# demo")
        sync_fn = self.ns["sync_skill_to_global_ides"]
        is_junc = self.ns["_is_windows_junction_or_symlink"]

        synced = sync_fn(skill_dir, "demo-skill", force=True)
        self.assertEqual(len(synced), 2)
        for dst in (
            self.fake_home / ".gemini" / "config" / "skills" / "demo-skill",
            self.fake_home / ".codex" / "skills" / "demo-skill",
        ):
            self.assertTrue(is_junc(dst), f"{dst} should be a junction/symlink")
            self.assertEqual(dst.resolve(strict=True), skill_dir.resolve())

    def test_sync_keeps_valid_existing_junction(self) -> None:
        skill_dir = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill", "# demo")
        sync_fn = self.ns["sync_skill_to_global_ides"]
        sync_fn(skill_dir, "demo-skill", force=True)

        with patch.object(subprocess, "run") as mock_run:
            synced = sync_fn(skill_dir, "demo-skill", force=True)
            self.assertEqual(len(synced), 2)
            mock_run.assert_not_called()

    def test_sync_replaces_junction_pointing_to_other_checkout_without_modifying_other(self) -> None:
        other_checkout = self._make_skill(self.root / "other_repo" / ".agents" / "skills", "demo-skill", "# OTHER")
        new_skill = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill", "# NEW", extra_ref="new ref")
        sync_fn = self.ns["sync_skill_to_global_ides"]

        sync_fn(other_checkout, "demo-skill", force=True)
        sync_fn(new_skill, "demo-skill", force=True)

        for dst in (
            self.fake_home / ".gemini" / "config" / "skills" / "demo-skill",
            self.fake_home / ".codex" / "skills" / "demo-skill",
        ):
            self.assertEqual(dst.resolve(strict=True), new_skill.resolve())
            self.assertEqual((dst / "SKILL.md").read_text(encoding="utf-8"), "# NEW")

        self.assertEqual((other_checkout / "SKILL.md").read_text(encoding="utf-8"), "# OTHER")
        self.assertFalse((other_checkout / "references").exists())

    def test_sync_purges_stale_flat_copy_and_fallback_copy(self) -> None:
        new_skill = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill", "# FRESH")
        gemini_dst = self.fake_home / ".gemini" / "config" / "skills" / "demo-skill"
        (gemini_dst / "references").mkdir(parents=True, exist_ok=True)
        (gemini_dst / "SKILL.md").write_text("# OLD", encoding="utf-8")
        (gemini_dst / "references" / "stale.md").write_text("stale", encoding="utf-8")

        sync_fn = self.ns["sync_skill_to_global_ides"]
        is_junc = self.ns["_is_windows_junction_or_symlink"]
        sync_fn(new_skill, "demo-skill", force=True)

        self.assertTrue(is_junc(gemini_dst))
        self.assertFalse((gemini_dst / "references" / "stale.md").exists())
        self.assertEqual((gemini_dst / "SKILL.md").read_text(encoding="utf-8"), "# FRESH")

        codex_dst = self.fake_home / ".codex" / "skills" / "demo-skill2"
        (codex_dst / "references").mkdir(parents=True, exist_ok=True)
        (codex_dst / "references" / "stale.md").write_text("stale2", encoding="utf-8")
        skill2 = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill2", "# CLEAN2")

        with patch.object(subprocess, "run", side_effect=OSError("mklink denied")):
            sync_fn(skill2, "demo-skill2", force=True)

        self.assertFalse((codex_dst / "references" / "stale.md").exists())
        self.assertEqual((codex_dst / "SKILL.md").read_text(encoding="utf-8"), "# CLEAN2")

    def test_sync_replaces_broken_junction(self) -> None:
        old_skill = self._make_skill(self.root / "temp_repo" / ".agents" / "skills", "demo-skill", "# TEMP")
        new_skill = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill", "# VALID")
        sync_fn = self.ns["sync_skill_to_global_ides"]

        sync_fn(old_skill, "demo-skill", force=True)
        shutil.rmtree(old_skill)

        sync_fn(new_skill, "demo-skill", force=True)
        for dst in (
            self.fake_home / ".gemini" / "config" / "skills" / "demo-skill",
            self.fake_home / ".codex" / "skills" / "demo-skill",
        ):
            self.assertEqual(dst.resolve(strict=True), new_skill.resolve())

    def test_sync_skipped_in_dev_staging_mode(self) -> None:
        skill_dir = self._make_skill(self.agente_root / ".agents" / "skills", "demo-skill", "# demo")
        sync_fn = self.ns["sync_skill_to_global_ides"]
        with patch.dict(os.environ, {"ACAD_MCP_DEV_NO_INSTALL": "1"}):
            self.assertEqual(sync_fn(skill_dir, "demo-skill"), [])

    # --- Suite 2: normalize_skill_loads + validate_lisp_safety ---

    def _lib(self) -> Path:
        return self.agente_root / "lisp-library"

    def test_leaf_load_rewritten_without_inlining(self) -> None:
        leaf = self._lib() / "leaf.lsp"
        leaf.write_text("(defun leaf:fn () 42)\n", encoding="utf-8")
        code = '(load "leaf.lsp") (leaf:fn)'

        self.ns["validate_lisp_safety"](code)
        out = self.ns["normalize_skill_loads"](code)
        self.assertIn(leaf.resolve().as_posix(), out)
        self.assertNotIn("MCP_BUNDLED_LOAD", out)

    def test_two_level_nested_load_bundles_parent_and_normalizes_core(self) -> None:
        core = self._lib() / "Agente" / "core.lsp"
        core.parent.mkdir(parents=True, exist_ok=True)
        core.write_text("(defun core:add (a b) (+ a b))\n", encoding="utf-8")
        mod_a = self._lib() / "Agente" / "mod_a.lsp"
        mod_a.write_text('(load "core.lsp")\n(defun mod:calc () (core:add 1 2))\n', encoding="utf-8")
        top = '(load "Agente/mod_a.lsp")\n(mod:calc)'

        self.ns["validate_lisp_safety"](top)
        out = self.ns["normalize_skill_loads"](top)
        self.ns["validate_lisp_structure"](out)
        self.ns["validate_lisp_safety"](out)
        self.assertIn("[MCP_BUNDLED_LOAD: mod_a.lsp]", out)
        self.assertIn(core.resolve().as_posix(), out)

    def test_three_level_nested_load_bundles_recursively(self) -> None:
        ag = self._lib() / "Agente"
        ag.mkdir(parents=True, exist_ok=True)
        core = ag / "core.lsp"
        core.write_text("(defun c:val () 1)", encoding="utf-8")
        mod_b = ag / "mod_b.lsp"
        mod_b.write_text('(load "core.lsp")\n(defun b:val () (c:val))', encoding="utf-8")
        mod_a = ag / "mod_a.lsp"
        mod_a.write_text('(load "mod_b.lsp")\n(defun a:val () (b:val))', encoding="utf-8")
        top = '(load "Agente/mod_a.lsp")\n(a:val)'

        self.ns["validate_lisp_safety"](top)
        out = self.ns["normalize_skill_loads"](top)
        self.ns["validate_lisp_structure"](out)
        self.assertIn("[MCP_BUNDLED_LOAD: mod_a.lsp]", out)
        self.assertIn("[MCP_BUNDLED_LOAD: mod_b.lsp]", out)
        self.assertIn(core.resolve().as_posix(), out)

    def test_sibling_relative_resolution_with_base_dir(self) -> None:
        sub = self._lib() / "sub"
        sub.mkdir(parents=True, exist_ok=True)
        sibling = sub / "helper.lsp"
        sibling.write_text("(defun sub:h () 7)", encoding="utf-8")
        parent = sub / "main.lsp"
        parent.write_text('(load "helper.lsp")\n(defun sub:m () (sub:h))', encoding="utf-8")

        out = self.ns["normalize_skill_loads"]('(load "sub/main.lsp")\n(sub:m)')
        self.ns["validate_lisp_structure"](out)
        self.assertIn(sibling.resolve().as_posix(), out)

    def test_circular_dependency_rejected_in_safety_and_normalize(self) -> None:
        ag = self._lib() / "Agente"
        ag.mkdir(parents=True, exist_ok=True)
        (ag / "a.lsp").write_text('(load "b.lsp")', encoding="utf-8")
        (ag / "b.lsp").write_text('(load "a.lsp")', encoding="utf-8")
        top = '(load "Agente/a.lsp")'

        with self.assertRaisesRegex(ValueError, "Circular"):
            self.ns["validate_lisp_safety"](top)
        with self.assertRaisesRegex(ValueError, "Circular"):
            self.ns["normalize_skill_loads"](top)

    def test_max_nesting_depth_rejected(self) -> None:
        ag = self._lib() / "Agente"
        ag.mkdir(parents=True, exist_ok=True)
        for i in range(7):
            nxt = f'(load "m{i + 1}.lsp")' if i < 6 else "(princ)"
            (ag / f"m{i}.lsp").write_text(nxt, encoding="utf-8")
        top = '(load "Agente/m0.lsp")'

        with self.assertRaisesRegex(ValueError, "nesting depth"):
            self.ns["validate_lisp_safety"](top)
        with self.assertRaisesRegex(ValueError, "nesting depth"):
            self.ns["normalize_skill_loads"](top)

    def test_forbidden_call_in_nested_submodule_blocked(self) -> None:
        ag = self._lib() / "Agente"
        ag.mkdir(parents=True, exist_ok=True)
        (ag / "evil.lsp").write_text('(startapp "calc.exe")', encoding="utf-8")
        (ag / "wrap.lsp").write_text('(load "evil.lsp")', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "startapp"):
            self.ns["validate_lisp_safety"]('(load "Agente/wrap.lsp")')

    def test_trailing_comment_without_newline_stays_balanced(self) -> None:
        ag = self._lib() / "Agente"
        ag.mkdir(parents=True, exist_ok=True)
        (ag / "core.lsp").write_text("(defun c:ok () T)", encoding="utf-8")
        (ag / "mod.lsp").write_text('(load "core.lsp")\n(defun m:ok () (c:ok)) ; trailing comment', encoding="utf-8")

        out = self.ns["normalize_skill_loads"]('(load "Agente/mod.lsp")\n(m:ok)')
        self.ns["validate_lisp_structure"](out)
        self.assertTrue(out.endswith("\n(m:ok)"))


if __name__ == "__main__":
    unittest.main()
