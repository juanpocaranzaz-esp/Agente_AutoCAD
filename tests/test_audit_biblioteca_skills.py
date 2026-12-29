#!/usr/bin/env python3
"""Unit and integration tests for cad-biblioteca-auditor/scripts/audit_biblioteca_skills.py."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
AUDITOR_SCRIPTS = REPO_ROOT / ".agents" / "skills" / "cad-biblioteca-auditor" / "scripts"
sys.path.insert(0, str(AUDITOR_SCRIPTS))

import audit_biblioteca_skills as auditor  # noqa: E402


class TestAuditBibliotecaSkills(unittest.TestCase):
    def setUp(self) -> None:
        self.cb_sync = auditor.extract_server_circuit_breaker_constants(
            REPO_ROOT / "mcp-autocad" / "server.py"
        )
        self.active_rules = self.cb_sync["active_rules"]

    def test_ast_sync_against_real_server_py(self) -> None:
        self.assertTrue(self.cb_sync["server_found"])
        self.assertEqual(self.cb_sync["parse_errors"], [])
        self.assertEqual(self.cb_sync["drift"], [])

    def test_validate_lisp_structure(self) -> None:
        self.assertEqual(auditor.validate_lisp_structure("(defun foo (x) (+ x 1))"), [])
        self.assertTrue(auditor.validate_lisp_structure("(defun foo (x) (+ x 1)"))
        self.assertTrue(auditor.validate_lisp_structure('(defun foo () "unclosed)'))
        self.assertTrue(auditor.validate_lisp_structure(";| unclosed block comment"))
        self.assertTrue(auditor.validate_lisp_structure("(defun foo ()))"))

    def test_agent_strict_circuit_breaker_and_headless_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            bad = tdir / "bad.lsp"
            bad.write_text(
                "\n".join([
                    '(startapp "calc.exe")',
                    '(setq f (open "C:/x.txt" "w"))',
                    '(command "SHELL" "dir")',
                    "(setq obj (vlax-get-acad-object))",
                    "(vla-get-count obj)",
                    "(defun *error* (msg) (princ msg))",
                    '(setvar "FILEDIA" 0)',
                ]),
                encoding="utf-8",
            )
            _, findings = auditor.audit_agent_lisp(
                bad, auditor.REPO_LISP_LIB, "Agente/bad.lsp", self.active_rules, [tdir]
            )
            codes = {f["code"] for f in findings}
            expected_critical = {
                "cb_forbidden_symbol",
                "cb_open_write_mode",
                "cb_forbidden_command",
                "headless_activex_forbidden",
                "global_error_handler_override",
                "filedia_not_restored",
            }
            for code in expected_critical:
                self.assertIn(code, codes)
            self.assertTrue(
                all(f["severity"] == "CRITICO" for f in findings if f["code"] in expected_critical)
            )

    def test_localized_error_in_agent_command_no_critical_false_positive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            f = tdir / "sample_agent.lsp"
            f.write_text(
                """
                (vl-load-com)
                (defun c:FOO (/ *error* x)
                  (defun *error* (msg) (princ msg))
                  (setq x (vl-string-trim " " " a "))
                  x
                )
                """,
                encoding="utf-8",
            )
            _, findings = auditor.audit_agent_lisp(
                f, auditor.REPO_LISP_LIB, "Agente/sample_agent.lsp", self.active_rules, [tdir]
            )
            codes = {x["code"]: x["severity"] for x in findings}
            self.assertNotIn("global_error_handler_override", codes)
            self.assertNotIn("missing_vl_load_com", codes)
            self.assertEqual(codes.get("interactive_command_in_agent_lib"), "MEJORA")

    def test_user_lisp_allows_gui_but_checks_filedia_and_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            gui_ok = tdir / "gui_ok.lsp"
            gui_ok.write_text(
                """
                (defun c:EXPORTAR (/ f obj)
                  (setq obj (vlax-get-acad-object))
                  (setq f (open "C:/tmp/out.csv" "w"))
                  (close f)
                  (princ)
                )
                """,
                encoding="utf-8",
            )
            _, f_ok = auditor.audit_user_lisp(
                gui_ok, "Usuario_directo/gui_ok.lsp", False, self.active_rules, [tdir]
            )
            self.assertEqual(f_ok, [])

            gui_bad = tdir / "gui_bad.lsp"
            gui_bad.write_text(
                '(defun c:BAD () (setvar "FILEDIA" 0) (princ))',
                encoding="utf-8",
            )
            _, f_bad = auditor.audit_user_lisp(
                gui_bad, "Usuario_directo/gui_bad.lsp", False, self.active_rules, [tdir]
            )
            self.assertEqual([x["code"] for x in f_bad], ["filedia_not_restored"])
            self.assertEqual(f_bad[0]["severity"], "CRITICO")

            # Same gui_ok checked as dual-mode MUST catch ActiveX and open "w"
            _, f_dual = auditor.audit_user_lisp(
                gui_ok, "Usuario_directo/gui_ok.lsp", True, self.active_rules, [tdir]
            )
            dual_codes = {x["code"] for x in f_dual}
            self.assertIn("headless_activex_forbidden", dual_codes)
            self.assertIn("cb_open_write_mode", dual_codes)

    def test_split_repo_cross_references_duplicates_and_memory_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent = root / "agent"
            lib = root / "external_lib"
            (agent / ".agents" / "skills" / "demo-skill").mkdir(parents=True)
            (agent / ".agents" / "rules").mkdir(parents=True)
            (agent / "lisp-library").mkdir(parents=True)
            (agent / "mcp-autocad").mkdir(parents=True)
            (lib / "Agente").mkdir(parents=True)
            (lib / "Usuario_directo").mkdir(parents=True)

            # Copy real server.py for AST sync
            (agent / "mcp-autocad" / "server.py").write_text(
                (REPO_ROOT / "mcp-autocad" / "server.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (agent / "MEMORY.md").write_text("X" * 21000, encoding="utf-8")
            (agent / "AGENTS.md").write_text(
                "See `.agents/rules/missing.md` and `lisp-library/Agente/old.lsp`.\n",
                encoding="utf-8",
            )
            (agent / ".agents" / "rules" / "curator-memory.md").write_text(
                "- *Lección 1:* A\n- *Lección 1:* B\n",
                encoding="utf-8",
            )
            (agent / ".agents" / "skills" / "demo-skill" / "SKILL.md").write_text(
                "---\nname: demo-skill\ndescription: demo\n---\nUsa `no_existe.lsp`.\n",
                encoding="utf-8",
            )
            (agent / "lisp-library" / "primitives.lsp").write_text("(defun p () 1)\n", encoding="utf-8")
            (lib / "Agente" / "primitives.lsp").write_text("(defun p () 1)\n", encoding="utf-8")
            (agent / "lisp-library" / "audit_topology.lsp").write_text("(defun a () 1)\n", encoding="utf-8")
            (lib / "Agente" / "audit_topology.lsp").write_text("(defun a () 2)\n", encoding="utf-8")
            (lib / "Agente" / "orphan.lsp").write_text("(defun mcp:x () 1)\n", encoding="utf-8")
            (lib / "Usuario_directo" / "MISSING.lsp").write_text("(defun c:MI_CMD () (princ))\n", encoding="utf-8")
            (lib / "LISP LISTA DE COMANDOS.txt").write_text("PARTE 1: INDICE\n\nPARTE 2: GUIA\n", encoding="utf-8")
            (lib / "README.md").write_text("Este repo tiene un espejo interno obsoleto.\n", encoding="utf-8")

            report = auditor.run_full_audit(agent, lib, days=7)
            codes = {f["code"] for f in report["findings"]}
            self.assertEqual(report["layout_mode"], "split_repo")
            self.assertIn("memory_exceeds_limit", codes)
            self.assertIn("agents_md_broken_path", codes)
            self.assertIn("legacy_lisp_library_path", codes)
            self.assertIn("broken_skill_lisp_ref", codes)
            self.assertIn("duplicate_mcp_core_module", codes)
            self.assertIn("diverged_duplicate_lisp", codes)
            self.assertIn("orphan_agent_lisp", codes)
            self.assertIn("missing_in_catalog", codes)
            self.assertIn("missing_command_in_catalog", codes)
            self.assertIn("curator_memory_dup_lesson", codes)
            self.assertIn("stale_readme_mirror_ref", codes)

    def test_integration_single_repo_agente_autocad(self) -> None:
        lisp_root = REPO_ROOT / "lisp-library"
        report = auditor.run_full_audit(REPO_ROOT, lisp_root, days=7)
        for key in (
            "generated_at_utc",
            "agent_root_path",
            "lisp_root_path",
            "layout_mode",
            "circuit_breaker_sync",
            "counts",
            "inventory",
            "metrics",
            "findings",
        ):
            self.assertIn(key, report)
        self.assertEqual(report["layout_mode"], "single_repo")
        self.assertEqual(report["circuit_breaker_sync"]["drift_count"], 0)
        self.assertEqual(report["circuit_breaker_sync"]["parse_error_count"], 0)
        self.assertEqual(report["counts"]["CRITICO"], 0)
        self.assertEqual(report["counts"]["MEDIO"], 0)
        self.assertEqual(report["counts"]["MEJORA"], 0)
        self.assertTrue(
            (REPO_ROOT / ".agents" / "skills" / "instalador" / "references" / "guia-fases-y-verificacion.md").is_file()
        )
        self.assertTrue(
            (REPO_ROOT / ".agents" / "subagents" / "audit-challenger.md").is_file()
        )
        self.assertLess(report["metrics"]["hygiene"]["memory_bytes"], 20480)
        # Ensure single-repo mode does not double-scan or emit split-repo false positives
        codes = {f["code"] for f in report["findings"]}
        self.assertNotIn("stale_readme_mirror_ref", codes)
        self.assertNotIn("legacy_lisp_library_path", codes)
        self.assertNotIn("duplicate_mcp_core_module", codes)
        self.assertNotIn("diverged_duplicate_lisp", codes)
        self.assertEqual(report["inventory"]["agent_lib_lsp_count"], 0)
        self.assertEqual(report["inventory"]["mcp_core_lsp_count"], 2)
        # Ensure our own new skill produces zero self-audit findings
        self_findings = [
            f for f in report["findings"]
            if "cad-biblioteca-auditor" in f["path"]
        ]
        self.assertEqual(self_findings, [])


if __name__ == "__main__":
    unittest.main()
