#!/usr/bin/env python3
"""
Deterministic auditor for AutoLISP libraries, Skills, rules, and MEMORY.md.

Pure Python stdlib implementation (no win32com, no fastmcp), safe to run
across Windows workstations and Linux/cloud runners.

Supports both repository layouts:
  - Single-repo: <agent-root>/lisp-library (default when no external root is set)
  - Split-repo:  <agent-root> + external <lisp-root> (with Agente/, Usuario_directo/,
                 and LISP LISTA DE COMANDOS.txt)

Suites:
  A. AST sync check against mcp-autocad/server.py circuit breaker constants.
  B. Strict headless AutoLISP validation for <agent-root>/lisp-library/*.lsp,
     <lisp-root>/Agente/*.lsp, and dual-mode Usuario_directo routines loaded
     headless by Skills.
  C. GUI-aware AutoLISP validation for <lisp-root>/Usuario_directo/*.lsp.
  D. Cross-reference traceability: Agente <-> Skills <-> Usuario_directo <->
     LISP LISTA DE COMANDOS.txt + helper duplication clusters.
  E. Repository hygiene: MEMORY.md 20 KB cap, SKILL.md sizes & frontmatter,
     duplicate MCP core modules (SHA-256), AGENTS.md path checks,
     curator-memory.md structure, split-repo README staleness, and git info.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# Fallback baseline snapshots synchronized with mcp-autocad/server.py.
# Suite A compares these directly against AST-parsed server.py definitions.
BUILTIN_FORBIDDEN_LISP_SYMBOLS: List[str] = [
    "startapp",
    "vl-file-delete",
    "vl-file-rename",
    "vl-file-copy",
    "vl-file-size",
    "vl-file-systime",
    "vl-directory-files",
    "vl-mkdir",
    "vl-registry-write",
    "vl-registry-delete",
    "vl-registry-read",
    "setenv",
    "eval",
    "read",
    "arxload",
    "arxunload",
    "autoarxload",
    "netload",
    "autoload",
    "vl-load-all",
    "vla-eval",
    "vla-runmacro",
    "vla-loaddvb",
    "vla-loadarx",
    "vl-vbaload",
    "vl-vbarun",
    "vla-getinterfaceobject",
    "vlax-import-type-library",
    "vlax-create-object",
    "vlax-get-or-create-object",
    "vlax-invoke",
    "vlax-invoke-method",
    "vla-sendcommand",
    r"dos_\w+",
]

BUILTIN_DANGEROUS_LISP_STRING_PATTERNS: List[str] = [
    r"\bShell\.Application\b",
    r"\bWScript\.Shell\b",
    r"\bScripting\.FileSystemObject\b",
]

BUILTIN_FORBIDDEN_COMMAND_NAMES: Set[str] = {
    "SHELL",
    "SH",
    "SCRIPT",
    "NETLOAD",
    "ARX",
    "APPLOAD",
    "VBALOAD",
    "VBARUN",
    "VBAMACRO",
}

BUILTIN_SAFE_PROPERTY_COMMANDS: Set[str] = {
    "LAYER",
    "-LAYER",
    "INSERT",
    "-INSERT",
    "STYLE",
    "-STYLE",
    "DIMSTYLE",
    "-DIMSTYLE",
    "TEXT",
    "-TEXT",
    "MTEXT",
    "-MTEXT",
    "CHANGE",
    "-CHANGE",
    "CHPROP",
    "-CHPROP",
    "RENAME",
    "-RENAME",
    "PURGE",
    "-PURGE",
    "COLOR",
    "-COLOR",
    "LINETYPE",
    "-LINETYPE",
    "ATTDEF",
    "-ATTDEF",
    "XREF",
    "-XREF",
    "IMAGE",
    "-IMAGE",
}

BUILTIN_DYNAMIC_STRING_BUILDERS: Set[str] = {
    "strcat",
    "chr",
    "substr",
    "read",
    "eval",
    "vl-symbol-name",
    "vl-list->string",
    "vl-string-translate",
    "vl-prin1-to-string",
    "vl-princ-to-string",
}

BUILTIN_MCP_CORE_MODULES: Set[str] = {
    "primitives.lsp",
    "audit_topology.lsp",
}

LAYER_NAME_OPTIONS: Set[str] = {
    "_SET", "-SET", "SET", "_S", "-S", "S",
    "_MAKE", "-MAKE", "MAKE", "_M", "-M", "M",
    "_NEW", "-NEW", "NEW", "_N", "-N", "N",
    "_RENAME", "-RENAME", "RENAME", "_R", "-R", "R",
    "_FREEZE", "-FREEZE", "FREEZE", "_F", "-F", "F",
    "_THAW", "-THAW", "THAW", "_T", "-T", "T",
    "_LOCK", "-LOCK", "LOCK", "_LO", "-LO", "LO",
    "_UNLOCK", "-UNLOCK", "UNLOCK", "_U", "-U", "U",
    "_ON", "-ON", "ON",
    "_OFF", "-OFF", "OFF",
    "_COLOR", "-COLOR", "COLOR", "_C", "-C", "C",
    "_LTYPE", "-LTYPE", "LTYPE", "_L", "-L", "L",
    "_LWEIGHT", "-LWEIGHT", "LWEIGHT", "_LW", "-LW", "LW",
    "_PLOT", "-PLOT", "PLOT", "_P", "-P", "P",
    "_DESCRIPTION", "-DESCRIPTION", "DESCRIPTION", "_D", "-D", "D",
}

LISP_TOKEN_DELIM_LEFT = r"(?<![a-zA-Z0-9_\-\*\+\/\=\<\>\!\?\$\%\~\:])"
LISP_TOKEN_DELIM_RIGHT = r"(?![a-zA-Z0-9_\-\*\+\/\=\<\>\!\?\$\%\~\:])"

COMMAND_INVOCATION_FORM_RE = re.compile(
    r"\(\s*(?:(?:vl-catch-all-apply|apply)\s+(?:'|\(quote\s+|\(function\s+)?(?:command(?:-s)?|vl-cmdf)\b|(?:command(?:-s)?|vl-cmdf)\b)",
    re.IGNORECASE,
)

LITERAL_LOAD_CALL_RE = re.compile(
    r'^\(\s*load\s+"((?:\\.|[^"\\])+)"(?:\s+(?:nil|t|\'[a-zA-Z0-9_\-]+|"[^"]*"))?\s*\)',
    re.IGNORECASE,
)

HEADLESS_ACTIVEX_PATTERNS: List[Tuple[str, str]] = [
    (rf"{LISP_TOKEN_DELIM_LEFT}vla-[a-zA-Z0-9_\-\*\+\?\>\<\=]+{LISP_TOKEN_DELIM_RIGHT}", "vla-*"),
    (rf"{LISP_TOKEN_DELIM_LEFT}vlax-get-acad-object{LISP_TOKEN_DELIM_RIGHT}", "vlax-get-acad-object"),
    (rf"{LISP_TOKEN_DELIM_LEFT}vlax-ename->vla-object{LISP_TOKEN_DELIM_RIGHT}", "vlax-ename->vla-object"),
    (rf"{LISP_TOKEN_DELIM_LEFT}vlax-get-property{LISP_TOKEN_DELIM_RIGHT}", "vlax-get-property"),
    (rf"{LISP_TOKEN_DELIM_LEFT}vlax-put-property{LISP_TOKEN_DELIM_RIGHT}", "vlax-put-property"),
    (rf"{LISP_TOKEN_DELIM_LEFT}vlax-get{LISP_TOKEN_DELIM_RIGHT}", "vlax-get"),
    (rf"{LISP_TOKEN_DELIM_LEFT}vlax-put{LISP_TOKEN_DELIM_RIGHT}", "vlax-put"),
]

# Drawing entity types that require Model Space assurance (67 . 0 / 410 . "Model").
MODEL_ENTITY_TYPES: Set[str] = {
    "LINE",
    "LWPOLYLINE",
    "POLYLINE",
    "TEXT",
    "MTEXT",
    "CIRCLE",
    "ARC",
    "INSERT",
    "DIMENSION",
    "HATCH",
    "SOLID",
    "SPLINE",
    "ELLIPSE",
    "POINT",
    "LEADER",
    "MULTILEADER",
}

MEMORY_LIMIT_BYTES = 20480
MEMORY_WARN_BYTES = 18000
SKILL_WARN_BYTES = 15000
SKILL_MEDIUM_BYTES = 22000
CURATOR_MEMORY_WARN_BYTES = 30000

HELPER_CLUSTERS: List[Tuple[str, str]] = [
    ("nominal_weight", r"(peso[-_]nominal|nominal[-_]weight)"),
    ("make_line", r"(make[-_]line|crear[-_]linea)"),
    ("make_text", r"(make[-_]text|crear[-_]texto)"),
    ("text_style", r"(obtener[-_]estilo[-_]texto|estilo[-_]oficial|text[-_]style)"),
    ("ensure_layer", r"(asegurar[-_]capa|ensure[-_]layer)"),
    ("pt_wcs", r"(pt[-_]wcs|ocs->wcs)"),
    ("json_escape", r"(num[-_]json|str[-_]json|escape[-_]json|pt[-_]json)"),
]

KNOWN_QUALIFIED_PREFIXES = ("mcp:", "mcp-", "UT:")

REPO_AGENT = "agent_repo"
REPO_LISP_LIB = "lisp_library"


def make_finding(
    severity: str,
    axis: str,
    code: str,
    repo: str,
    path: str,
    summary: str,
    line: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Builds a structured finding dict."""
    item: Dict[str, Any] = {
        "severity": severity,  # CRITICO | MEDIO | MEJORA
        "axis": axis,          # circuit_breaker | autolisp | traceability | skills_memory | hygiene
        "code": code,
        "repo": repo,
        "path": path,
        "summary": summary,
    }
    if line is not None:
        item["line"] = line
    if details:
        item["details"] = details
    return item


def read_lisp_file(path: Path) -> Tuple[str, str]:
    """Reads an AutoLISP file supporting UTF-8 (with/without BOM) and cp1252 fallback."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "cp1252"


def read_text_file(path: Path) -> str:
    """Reads a text/markdown file supporting UTF-8 (with/without BOM) and cp1252 fallback."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def sha256_file(path: Path) -> str:
    """Returns SHA-256 hex digest for a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def line_number_at(text: str, pos: int) -> int:
    """Returns 1-based line number for character offset."""
    return text.count("\n", 0, max(0, pos)) + 1


def strip_lisp_comments(lisp_code: str, mask_strings: bool = False) -> str:
    """
    Mirrors mcp-autocad/server.py strip_lisp_comments:
    Removes ;|...|; and ;... comments outside strings while preserving offsets.
    When mask_strings=True, also replaces characters inside string literals with spaces.
    """
    out_chars: List[str] = []
    i = 0
    n = len(lisp_code)
    in_str = False
    esc = False
    in_block_comment = False
    in_line_comment = False

    while i < n:
        ch = lisp_code[i]
        nxt = lisp_code[i + 1] if i + 1 < n else ""

        if in_block_comment:
            if ch == "|" and nxt == ";":
                in_block_comment = False
                out_chars.append("  ")
                i += 2
                continue
            out_chars.append(ch if ch in ("\r", "\n") else " ")
            i += 1
            continue

        if in_line_comment:
            if ch in ("\r", "\n"):
                in_line_comment = False
                out_chars.append(ch)
            else:
                out_chars.append(" ")
            i += 1
            continue

        if in_str:
            if esc:
                esc = False
                out_chars.append(ch if (not mask_strings or ch in ("\r", "\n")) else " ")
            elif ch == "\\":
                esc = True
                out_chars.append(ch if not mask_strings else " ")
            elif ch == '"':
                in_str = False
                out_chars.append('"')
            else:
                out_chars.append(ch if (not mask_strings or ch in ("\r", "\n")) else " ")
            i += 1
            continue

        if ch == ";" and nxt == "|":
            in_block_comment = True
            out_chars.append("  ")
            i += 2
            continue
        if ch == ";":
            in_line_comment = True
            out_chars.append(" ")
            i += 1
            continue
        if ch == '"':
            in_str = True
            out_chars.append('"')
            i += 1
            continue

        out_chars.append(ch)
        i += 1

    return "".join(out_chars)


def validate_lisp_structure(lisp_code: str) -> List[str]:
    """Checks balanced parentheses, string literals, and block comments."""
    errors: List[str] = []
    paren_depth = 0
    in_str = False
    esc = False
    in_block_comment = False
    in_line_comment = False
    i = 0
    n = len(lisp_code)

    while i < n:
        ch = lisp_code[i]
        nxt = lisp_code[i + 1] if i + 1 < n else ""

        if in_block_comment:
            if ch == "|" and nxt == ";":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_line_comment:
            if ch in ("\r", "\n"):
                in_line_comment = False
            i += 1
            continue

        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue

        if ch == ";" and nxt == "|":
            in_block_comment = True
            i += 2
            continue

        if ch == ";":
            in_line_comment = True
            i += 1
            continue

        if ch == '"':
            in_str = True
            i += 1
            continue

        if ch == "(":
            paren_depth += 1
            i += 1
            continue

        if ch == ")":
            paren_depth -= 1
            if paren_depth < 0:
                errors.append(
                    f"Paréntesis desbalanceados: ')' inesperado en línea {line_number_at(lisp_code, i)}."
                )
                return errors
            i += 1
            continue

        i += 1

    if in_str:
        errors.append("Literal de texto (string '\"') sin cerrar.")
    if in_block_comment:
        errors.append("Comentario en bloque ';|...|;' sin cerrar.")
    if paren_depth != 0:
        errors.append(f"Paréntesis desbalanceados: {paren_depth} '(' sin cerrar.")
    return errors


def _extract_s_expression(text: str, start_idx: int) -> Tuple[str, int]:
    """Extracts a balanced S-expression starting at start_idx, returning (expr, end_idx_exclusive)."""
    depth = 0
    in_s = False
    esc = False
    for i in range(start_idx, len(text)):
        ch = text[i]
        if in_s:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_s = False
        else:
            if ch == '"':
                in_s = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return text[start_idx : i + 1], i + 1
    return text[start_idx:], len(text)


def extract_server_circuit_breaker_constants(server_py_path: Path) -> Dict[str, Any]:
    """
    Parses mcp-autocad/server.py via ast.parse() (never importing it) to extract
    Circuit Breaker constants and detect drift against builtin snapshots.
    """
    target_names: Dict[str, Any] = {
        "FORBIDDEN_LISP_SYMBOLS": BUILTIN_FORBIDDEN_LISP_SYMBOLS,
        "DANGEROUS_LISP_STRING_PATTERNS": BUILTIN_DANGEROUS_LISP_STRING_PATTERNS,
        "FORBIDDEN_COMMAND_NAMES": BUILTIN_FORBIDDEN_COMMAND_NAMES,
        "SAFE_PROPERTY_COMMANDS": BUILTIN_SAFE_PROPERTY_COMMANDS,
        "DYNAMIC_STRING_BUILDERS": BUILTIN_DYNAMIC_STRING_BUILDERS,
        "_MCP_CORE_MODULES": BUILTIN_MCP_CORE_MODULES,
    }
    extracted: Dict[str, Any] = {}
    parse_errors: List[str] = []

    if not server_py_path.is_file():
        return {
            "server_found": False,
            "active_rules": {k: (list(v) if isinstance(v, list) else set(v)) for k, v in target_names.items()},
            "drift": [],
            "parse_errors": [f"No se encontró {server_py_path}"],
        }

    source = read_text_file(server_py_path)
    try:
        tree = ast.parse(source, filename=str(server_py_path))
    except SyntaxError as exc:
        return {
            "server_found": True,
            "active_rules": {k: (list(v) if isinstance(v, list) else set(v)) for k, v in target_names.items()},
            "drift": [],
            "parse_errors": [f"Error de sintaxis Python al parsear server.py: {exc}"],
        }

    for node in tree.body:
        name: Optional[str] = None
        value_node: Optional[ast.AST] = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            value_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            name = node.target.id
            value_node = node.value
        if name in target_names and value_node is not None:
            try:
                extracted[name] = ast.literal_eval(value_node)
            except (ValueError, SyntaxError) as exc:
                parse_errors.append(f"No se pudo evaluar literalmente {name}: {exc}")

    drift: List[Dict[str, Any]] = []
    active_rules: Dict[str, Any] = {}
    for name, builtin_val in target_names.items():
        if name not in extracted:
            parse_errors.append(f"Constante '{name}' no encontrada en server.py.")
            active_rules[name] = list(builtin_val) if isinstance(builtin_val, list) else set(builtin_val)
            continue
        server_val = extracted[name]
        b_set = set(builtin_val)
        s_set = set(server_val)
        added = sorted(s_set - b_set)
        removed = sorted(b_set - s_set)
        if added or removed:
            drift.append({
                "constant": name,
                "added_in_server": added,
                "removed_in_server": removed,
            })
        active_rules[name] = list(server_val) if isinstance(builtin_val, list) else set(server_val)

    return {
        "server_found": True,
        "active_rules": active_rules,
        "drift": drift,
        "parse_errors": parse_errors,
    }


def extract_lisp_defuns(lisp_code: str) -> List[Dict[str, Any]]:
    """Extracts top-level and nested (defun name (args / locals) ...) metadata."""
    scan = strip_lisp_comments(lisp_code, mask_strings=False)
    masked = strip_lisp_comments(lisp_code, mask_strings=True)
    defun_re = re.compile(r"\(\s*defun\s+([^\s()\"']+)\s*\(", re.IGNORECASE)
    results: List[Dict[str, Any]] = []

    for m in defun_re.finditer(masked):
        name = m.group(1)
        start_idx = m.start()
        arg_list_start = m.end() - 1
        arg_list_str, _ = _extract_s_expression(scan, arg_list_start)
        _, end_idx = _extract_s_expression(scan, start_idx)
        inner = arg_list_str[1:-1].strip() if arg_list_str.startswith("(") and arg_list_str.endswith(")") else ""
        tokens = [t for t in re.split(r"\s+", inner) if t]
        if "/" in tokens:
            slash_i = tokens.index("/")
            args = tokens[:slash_i]
            locals_list = tokens[slash_i + 1 :]
        else:
            args = tokens
            locals_list = []
        has_local_error = any(tok.lower() == "*error*" for tok in locals_list)
        results.append({
            "name": name,
            "name_lower": name.lower(),
            "is_command": name.lower().startswith("c:"),
            "command_name": name[2:] if name.lower().startswith("c:") else None,
            "args": args,
            "locals": locals_list,
            "has_local_error": has_local_error,
            "line": line_number_at(lisp_code, start_idx),
            "start_idx": start_idx,
            "end_idx": end_idx,
        })

    return results


def _is_forbidden_cmd_string(raw_str: str, forbidden_cmds: Set[str]) -> bool:
    clean = re.sub(r"^[_.\-\s]+", "", raw_str).strip().upper()
    clean_unesc = re.sub(r"\\[nNrtP~]", " ", clean)
    first_word = re.split(r"[\s\r\n\t]+", clean_unesc)[0] if clean_unesc else ""
    return first_word in forbidden_cmds


def _check_command_shell_invocations(
    scan_target: str,
    active_rules: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """5-rule command/vl-cmdf audit mirrored from mcp-autocad/server.py."""
    issues: List[Dict[str, Any]] = []
    forbidden_cmds: Set[str] = active_rules["FORBIDDEN_COMMAND_NAMES"]
    safe_prop_cmds: Set[str] = active_rules["SAFE_PROPERTY_COMMANDS"]
    dyn_builders: Set[str] = active_rules["DYNAMIC_STRING_BUILDERS"]

    tainted_vars: Set[str] = set()
    for m in re.finditer(r"\(\s*setq\b", scan_target, re.IGNORECASE):
        form, _ = _extract_s_expression(scan_target, m.start())
        head_m = re.match(r"^\(\s*setq\b", form, re.IGNORECASE)
        if not head_m:
            continue
        body = form[head_m.end() : -1].strip() if form.endswith(")") else form[head_m.end() :].strip()
        tokens: List[Tuple[str, str]] = []
        pos = 0
        while pos < len(body):
            while pos < len(body) and body[pos] in " \t\r\n":
                pos += 1
            if pos >= len(body):
                break
            if body[pos] == '"':
                s_end = pos + 1
                esc = False
                while s_end < len(body):
                    if esc:
                        esc = False
                    elif body[s_end] == "\\":
                        esc = True
                    elif body[s_end] == '"':
                        s_end += 1
                        break
                    s_end += 1
                tokens.append(("str", body[pos:s_end]))
                pos = s_end
            elif body[pos] == "(":
                sub_sexpr, _ = _extract_s_expression(body, pos)
                tokens.append(("expr", sub_sexpr))
                pos += len(sub_sexpr)
            else:
                sym_start = pos
                while pos < len(body) and body[pos] not in ' \t\r\n()"':
                    pos += 1
                tokens.append(("sym", body[sym_start:pos]))

        idx = 0
        while idx + 1 < len(tokens):
            var_type, var_name = tokens[idx]
            val_type, val_content = tokens[idx + 1]
            if var_type == "sym":
                is_tainted = False
                if val_type == "str":
                    raw_val = val_content[1:-1] if len(val_content) >= 2 else val_content.strip('"')
                    if _is_forbidden_cmd_string(raw_val, forbidden_cmds):
                        is_tainted = True
                elif val_type == "sym":
                    if val_content.lower() in tainted_vars:
                        is_tainted = True
                elif val_type == "expr":
                    for d_func in dyn_builders:
                        if re.search(rf"\(\s*{re.escape(d_func)}\b", val_content, re.IGNORECASE):
                            is_tainted = True
                            break
                    if not is_tainted:
                        for str_m in re.finditer(r'"((?:\\.|[^"\\])*)"', val_content):
                            if _is_forbidden_cmd_string(str_m.group(1), forbidden_cmds):
                                is_tainted = True
                                break
                    if not is_tainted:
                        masked_expr = strip_lisp_comments(val_content, mask_strings=True)
                        for t_var in tainted_vars:
                            if re.search(
                                rf"{LISP_TOKEN_DELIM_LEFT}{re.escape(t_var)}{LISP_TOKEN_DELIM_RIGHT}",
                                masked_expr,
                                re.IGNORECASE,
                            ):
                                is_tainted = True
                                break
                if is_tainted:
                    tainted_vars.add(var_name.lower())
            idx += 2

    masked_all = strip_lisp_comments(scan_target, mask_strings=True)
    valid_cmd_head_spans = [
        (m.start(), m.end()) for m in COMMAND_INVOCATION_FORM_RE.finditer(scan_target)
    ]
    cmd_sym_re = re.compile(
        rf"{LISP_TOKEN_DELIM_LEFT}(?:command(?:-s)?|vl-cmdf){LISP_TOKEN_DELIM_RIGHT}",
        re.IGNORECASE,
    )
    for sym_m in cmd_sym_re.finditer(masked_all):
        s_pos = sym_m.start()
        if not any(h_start <= s_pos <= h_end for h_start, h_end in valid_cmd_head_spans):
            issues.append({
                "code": "cb_indirect_command_ref",
                "line": line_number_at(scan_target, s_pos),
                "message": f"Referencia indirecta a '{sym_m.group(0)}' fuera de invocación directa.",
            })

    for m in COMMAND_INVOCATION_FORM_RE.finditer(scan_target):
        form, _ = _extract_s_expression(scan_target, m.start())
        masked_form = strip_lisp_comments(form, mask_strings=True)
        line = line_number_at(scan_target, m.start())

        for d_func in dyn_builders:
            if re.search(rf"\(\s*{re.escape(d_func)}{LISP_TOKEN_DELIM_RIGHT}", masked_form, re.IGNORECASE):
                issues.append({
                    "code": "cb_dynamic_cmd_builder",
                    "line": line,
                    "message": f"Constructor dinámico '({d_func} ...)' prohibido dentro de command/vl-cmdf.",
                })

        for t_var in tainted_vars:
            if re.search(
                rf"{LISP_TOKEN_DELIM_LEFT}{re.escape(t_var)}{LISP_TOKEN_DELIM_RIGHT}",
                masked_form,
                re.IGNORECASE,
            ):
                issues.append({
                    "code": "cb_tainted_cmd_var",
                    "line": line,
                    "message": f"Variable contaminada '{t_var}' usada en command/vl-cmdf.",
                })

        direct_match = re.match(r"^\(\s*(command(?:-s)?|vl-cmdf)\b", form, re.IGNORECASE)
        if direct_match:
            args_body = (
                form[direct_match.end() : -1].strip()
                if form.endswith(")")
                else form[direct_match.end() :].strip()
            )
            if not args_body:
                continue
            pos = 0
            while pos < len(args_body) and args_body[pos] in " \t\r\n":
                pos += 1
            if pos < len(args_body):
                if args_body[pos] == '"':
                    pass
                elif args_body[pos] == "(":
                    issues.append({
                        "code": "cb_dynamic_cmd_name",
                        "line": line,
                        "message": "Nombre de comando dinámico en command/vl-cmdf.",
                    })
                else:
                    sym_end = pos
                    while sym_end < len(args_body) and args_body[sym_end] not in ' \t\r\n()"':
                        sym_end += 1
                    var_name = args_body[pos:sym_end]
                    issues.append({
                        "code": "cb_variable_cmd_name",
                        "line": line,
                        "message": f"Nombre de comando en variable '{var_name}' en command/vl-cmdf.",
                    })
        else:
            apply_match = re.match(
                r"^\(\s*(?:vl-catch-all-apply|apply)\s+(?:'|\(\s*quote\s+|\(\s*function\s+)?(?:command(?:-s)?|vl-cmdf)\b\s*\)?",
                form,
                re.IGNORECASE,
            )
            if apply_match:
                rest_apply = (
                    form[apply_match.end() : -1].strip()
                    if form.endswith(")")
                    else form[apply_match.end() :].strip()
                )
                if not re.match(
                    r'^(?:\'\(\s*"|\(\s*quote\s+\(\s*"|\(\s*list\s+")',
                    rest_apply,
                    re.IGNORECASE,
                ):
                    issues.append({
                        "code": "cb_dynamic_apply_command",
                        "line": line,
                        "message": "Lista de argumentos dinámica en apply command/vl-cmdf.",
                    })

        str_matches = list(re.finditer(r'"((?:\\.|[^"\\])*)"', form))
        if not str_matches:
            continue
        primary_cmd_raw = str_matches[0].group(1)
        if _is_forbidden_cmd_string(primary_cmd_raw, forbidden_cmds):
            issues.append({
                "code": "cb_forbidden_command",
                "line": line,
                "message": f"Comando prohibido '{primary_cmd_raw}' detectado en AutoLISP.",
            })
            continue

        primary_clean = re.sub(r"^[_.\-\s]+", "", primary_cmd_raw).strip().upper()
        is_property_cmd = primary_clean in safe_prop_cmds

        for idx in range(1, len(str_matches)):
            arg_str = str_matches[idx].group(1)
            if not _is_forbidden_cmd_string(arg_str, forbidden_cmds):
                continue

            has_cmd_prefix = bool(re.match(r"^[_.\-]", arg_str.strip()))
            has_internal_args = bool(re.search(r"[\s\r\n\t\\]", arg_str.strip()))
            terminated_before = any(str_matches[k].group(1) == "" for k in range(idx))
            is_safe_param = False
            allow_selection_terminator = (
                primary_clean in ("CHPROP", "-CHPROP", "CHANGE", "-CHANGE")
                and sum(1 for k in range(idx) if str_matches[k].group(1) == "") <= 1
            )
            if (
                is_property_cmd
                and not has_cmd_prefix
                and not has_internal_args
                and (not terminated_before or allow_selection_terminator)
            ):
                prev_str = str_matches[idx - 1].group(1).strip().upper() if idx > 0 else ""
                prev2_str = str_matches[idx - 2].group(1).strip().upper() if idx > 1 else ""
                next_str = (
                    str_matches[idx + 1].group(1).strip().upper()
                    if idx + 1 < len(str_matches)
                    else ""
                )
                layer_val_opts = {
                    "_COLOR", "-COLOR", "COLOR", "_C", "-C", "C",
                    "_LTYPE", "-LTYPE", "LTYPE", "_L", "-L", "L",
                    "_LWEIGHT", "-LWEIGHT", "LWEIGHT", "_LW", "-LW", "LW",
                }
                if primary_clean in ("LAYER", "-LAYER"):
                    if prev_str in LAYER_NAME_OPTIONS or (
                        prev2_str in layer_val_opts
                        and prev_str not in LAYER_NAME_OPTIONS
                        and prev_str != ""
                    ):
                        if next_str == "" or next_str in LAYER_NAME_OPTIONS:
                            is_safe_param = True
                elif primary_clean in ("INSERT", "-INSERT", "STYLE", "-STYLE"):
                    if idx == 1:
                        is_safe_param = True
                elif primary_clean in ("TEXT", "-TEXT"):
                    trailing = (
                        form[str_matches[idx].end() : -1].strip()
                        if form.endswith(")")
                        else form[str_matches[idx].end() :].strip()
                    )
                    if idx == len(str_matches) - 1 and trailing == "":
                        if idx == 1 or (
                            idx == 2
                            and prev_str in (
                                "_J", "-J", "J", "_S", "-S", "S",
                                "_C", "_M", "_R", "_TL", "_TC", "_TR",
                                "_ML", "_MC", "_MR", "_BL", "_BC", "_BR",
                            )
                        ):
                            is_safe_param = True
                elif primary_clean in ("MTEXT", "-MTEXT"):
                    if idx == len(str_matches) - 1 or (
                        idx == len(str_matches) - 2 and next_str == ""
                    ):
                        is_safe_param = True
                elif primary_clean in ("PURGE", "-PURGE"):
                    purge_cats = {
                        "_LA", "-LA", "LA", "_LAYERS", "_B", "-B", "B",
                        "_BLOCKS", "_ST", "_D", "_LT", "_MA", "_SH", "_TR",
                    }
                    if idx == 2 and prev_str in purge_cats and next_str in ("_N", "N", "_Y", "Y", ""):
                        is_safe_param = True
                elif primary_clean in ("RENAME", "-RENAME"):
                    rename_cats = {
                        "_LA", "-LA", "LA", "_B", "-B", "B",
                        "_ST", "_D", "_LT", "_U", "_VI", "_VP",
                    }
                    if (idx == 2 and prev_str in rename_cats) or (
                        idx == 3 and prev2_str in rename_cats
                    ):
                        is_safe_param = True
                elif primary_clean in ("CHPROP", "-CHPROP", "CHANGE", "-CHANGE"):
                    if prev_str in (
                        "_LA", "-LA", "LA", "_LAYER", "_LT", "_LTYPE", "_C", "_COLOR"
                    ) and (next_str == "" or next_str.startswith("_")):
                        is_safe_param = True
                elif primary_clean in ("DIMSTYLE", "-DIMSTYLE"):
                    if idx == 1 or prev_str in ("_R", "_RESTORE", "R", "_S", "_SAVE", "S"):
                        is_safe_param = True

            if not is_safe_param:
                issues.append({
                    "code": "cb_forbidden_command_arg",
                    "line": line,
                    "message": f"Comando prohibido '{arg_str}' detectado como argumento en command/vl-cmdf.",
                })

    return issues


def _check_open_calls_whitelist(scan_target: str, masked_target: str) -> List[Dict[str, Any]]:
    """Checks that every token 'open' is a direct read-only call (open <expr> \"r\")."""
    issues: List[Dict[str, Any]] = []
    open_token_re = re.compile(rf"{LISP_TOKEN_DELIM_LEFT}open{LISP_TOKEN_DELIM_RIGHT}", re.IGNORECASE)
    for match in open_token_re.finditer(masked_target):
        line = line_number_at(scan_target, match.start())
        idx = match.start() - 1
        while idx >= 0 and masked_target[idx].isspace():
            idx -= 1
        if idx < 0 or masked_target[idx] != "(":
            issues.append({
                "code": "cb_open_indirect",
                "line": line,
                "message": "Uso indirecto o citado del símbolo 'open' prohibido por Circuit Breaker.",
            })
            continue

        i = match.end()
        n = len(scan_target)
        while i < n and scan_target[i].isspace():
            i += 1
        if i >= n:
            issues.append({"code": "cb_open_malformed", "line": line, "message": "Llamada (open ...) incompleta."})
            continue

        if scan_target[i] == '"':
            i += 1
            esc = False
            while i < n:
                ch = scan_target[i]
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    i += 1
                    break
                i += 1
        elif scan_target[i] == "(":
            depth = 0
            in_s = False
            esc = False
            while i < n:
                ch = scan_target[i]
                if in_s:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_s = False
                else:
                    if ch == '"':
                        in_s = True
                    elif ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                i += 1
        else:
            while i < n and not scan_target[i].isspace() and scan_target[i] not in "()":
                i += 1

        while i < n and scan_target[i].isspace():
            i += 1
        if i >= n:
            issues.append({"code": "cb_open_malformed", "line": line, "message": "Falta argumento de modo en (open ...)."})
            continue

        mode_match = re.match(r'^"(?:r|R)"', scan_target[i:], re.IGNORECASE)
        if not mode_match:
            issues.append({
                "code": "cb_open_write_mode",
                "line": line,
                "message": "AutoLISP 'open' solo está permitido en modo lectura (\"r\") en headless.",
            })
            continue

        i += mode_match.end()
        while i < n and scan_target[i].isspace():
            i += 1
        if i >= n or scan_target[i] != ")":
            issues.append({
                "code": "cb_open_malformed",
                "line": line,
                "message": "Argumentos extra o forma sin cerrar en (open ...).",
            })

    return issues


def check_lisp_circuit_breaker(
    lisp_code: str,
    active_rules: Dict[str, Any],
    allowed_roots: Sequence[Path],
) -> List[Dict[str, Any]]:
    """Checks AutoLISP code against all Circuit Breaker rules from server.py."""
    issues: List[Dict[str, Any]] = []
    scan_target = strip_lisp_comments(lisp_code, mask_strings=False)
    masked_target = strip_lisp_comments(lisp_code, mask_strings=True)

    for sym in active_rules["FORBIDDEN_LISP_SYMBOLS"]:
        pat = rf"{LISP_TOKEN_DELIM_LEFT}{sym}{LISP_TOKEN_DELIM_RIGHT}"
        for m in re.finditer(pat, masked_target, re.IGNORECASE):
            issues.append({
                "code": "cb_forbidden_symbol",
                "line": line_number_at(lisp_code, m.start()),
                "message": f"Símbolo prohibido por Circuit Breaker: '{m.group(0).strip()}'.",
            })

    for pat in active_rules["DANGEROUS_LISP_STRING_PATTERNS"]:
        for m in re.finditer(pat, scan_target, re.IGNORECASE):
            issues.append({
                "code": "cb_forbidden_string",
                "line": line_number_at(lisp_code, m.start()),
                "message": f"Cadena peligrosa prohibida por Circuit Breaker: '{m.group(0)}'.",
            })

    issues.extend(_check_command_shell_invocations(scan_target, active_rules))
    issues.extend(_check_open_calls_whitelist(scan_target, masked_target))

    resolved_roots = [r.resolve() for r in allowed_roots]
    for load_match in re.finditer(r"\(\s*load\b", masked_target, re.IGNORECASE):
        pos = load_match.start()
        line = line_number_at(lisp_code, pos)
        call_match = LITERAL_LOAD_CALL_RE.match(scan_target[pos:])
        if not call_match:
            issues.append({
                "code": "cb_dynamic_load",
                "line": line,
                "message": "Llamada (load ...) dinámica o no literal prohibida por Circuit Breaker.",
            })
            continue
        raw_target = call_match.group(1).replace("\\\\", "\\")
        cand = Path(raw_target)
        if cand.suffix == "":
            cand = cand.with_suffix(".lsp")
        if cand.suffix.lower() != ".lsp":
            issues.append({
                "code": "cb_invalid_load_ext",
                "line": line,
                "message": f'(load "{raw_target}") debe apuntar a un archivo .lsp.',
            })
            continue
        if cand.is_absolute():
            cand_resolved = cand.resolve()
            in_allowed = any(
                cand_resolved == r or r in cand_resolved.parents
                for r in resolved_roots
            )
            if not in_allowed:
                issues.append({
                    "code": "cb_load_outside_roots",
                    "line": line,
                    "message": f'(load "{raw_target}") fuera de raíces permitidas.',
                })
        else:
            found = False
            for r in resolved_roots:
                for sub in (cand, Path("Agente") / cand, Path("Usuario_directo") / cand):
                    if (r / sub).resolve().exists():
                        found = True
                        break
                if found:
                    break
            if not found:
                issues.append({
                    "code": "cb_load_missing_target",
                    "line": line,
                    "message": f'(load "{raw_target}") no resuelve a un archivo .lsp existente.',
                })

    return issues


def _find_error_handlers(lisp_code: str, defuns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Finds (defun *error* ...) occurrences and checks if enclosing defun localizes *error*."""
    masked = strip_lisp_comments(lisp_code, mask_strings=True)
    handlers: List[Dict[str, Any]] = []
    err_re = re.compile(r"\(\s*defun\s+\*error\*(?=[\s(])", re.IGNORECASE)
    for m in err_re.finditer(masked):
        pos = m.start()
        line = line_number_at(lisp_code, pos)
        enclosing: Optional[Dict[str, Any]] = None
        for df in defuns:
            if df["start_idx"] < pos < df["end_idx"] and df["name_lower"] != "*error*":
                if enclosing is None or df["start_idx"] > enclosing["start_idx"]:
                    enclosing = df
        localized = bool(enclosing and enclosing["has_local_error"])
        has_save_restore = bool(
            re.search(r"\(\s*setq\s+[a-zA-Z0-9_\-\*]+\s+\*error\*", masked, re.IGNORECASE)
            and re.search(r"\(\s*setq\s+\*error\*\s+[a-zA-Z0-9_\-\*]+", masked, re.IGNORECASE)
        )
        handlers.append({
            "line": line,
            "enclosing": enclosing["name"] if enclosing else None,
            "localized": localized,
            "has_save_restore": has_save_restore,
        })
    return handlers


def _check_entmake_model_space(masked_target: str, scan_target: str) -> Optional[Dict[str, Any]]:
    """
    Detects files creating drawing entities via entmake without ensuring Model Space
    via (67 . 0)/(410 . "Model") or (setvar "CTAB" "Model")/(setvar "TILEMODE" 1).
    Table-only entmakes (LAYER, STYLE, LTYPE, etc.) are ignored.
    """
    has_ctab_guard = bool(
        re.search(r'setvar\s+"CTAB"\s+"Model"|setvar\s+"TILEMODE"\s+1', scan_target, re.IGNORECASE)
    )
    has_67_410 = bool(
        re.search(r"\(\s*67\s*\.\s*0\s*\)", scan_target)
        and re.search(r'\(\s*410\s*\.\s*"Model"\s*\)', scan_target, re.IGNORECASE)
    )
    if has_ctab_guard and has_67_410:
        return None

    created_types: Set[str] = set()
    for m in re.finditer(r"\(\s*entmake\b", masked_target, re.IGNORECASE):
        form, _ = _extract_s_expression(scan_target, m.start())
        for tm in re.finditer(r'\(\s*0\s*\.\s*"([A-Z0-9_]+)"\s*\)', form, re.IGNORECASE):
            etype = tm.group(1).upper()
            if etype in MODEL_ENTITY_TYPES:
                created_types.add(etype)

    if not created_types:
        return None

    missing: List[str] = []
    if not has_67_410:
        missing.append('(67 . 0) / (410 . "Model")')
    if not has_ctab_guard:
        missing.append('(setvar "CTAB" "Model") / (setvar "TILEMODE" 1)')
    return {
        "entity_types": sorted(created_types),
        "missing": missing,
    }


def _check_filedia_hygiene(scan_target: str) -> bool:
    """Returns True if FILEDIA is set to 0 without restoring FILEDIA to 1."""
    sets_zero = bool(re.search(r'\(\s*setvar\s+"FILEDIA"\s+0\s*\)', scan_target, re.IGNORECASE))
    sets_one = bool(re.search(r'\(\s*setvar\s+"FILEDIA"\s+1\s*\)', scan_target, re.IGNORECASE))
    return sets_zero and not sets_one


def audit_agent_lisp(
    file_path: Path,
    repo_label: str,
    rel_path: str,
    active_rules: Dict[str, Any],
    allowed_roots: Sequence[Path],
    is_dual_mode: bool = False,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Audits a headless (or dual-mode) AutoLISP file with strict rules."""
    content, encoding = read_lisp_file(file_path)
    findings: List[Dict[str, Any]] = []
    struct_errors = validate_lisp_structure(content)
    for err in struct_errors:
        findings.append(
            make_finding("CRITICO", "autolisp", "lisp_syntax_balance", repo_label, rel_path, err)
        )

    defuns = extract_lisp_defuns(content) if not struct_errors else []
    scan_target = strip_lisp_comments(content, mask_strings=False)
    masked_target = strip_lisp_comments(content, mask_strings=True)

    # Circuit Breaker
    if not struct_errors:
        for cb in check_lisp_circuit_breaker(content, active_rules, allowed_roots):
            findings.append(
                make_finding(
                    "CRITICO",
                    "circuit_breaker",
                    cb["code"],
                    repo_label,
                    rel_path,
                    cb["message"],
                    line=cb["line"],
                )
            )

    # ActiveX GUI calls forbidden in headless
    for pat, label in HEADLESS_ACTIVEX_PATTERNS:
        m = re.search(pat, masked_target, re.IGNORECASE)
        if m:
            findings.append(
                make_finding(
                    "CRITICO",
                    "autolisp",
                    "headless_activex_forbidden",
                    repo_label,
                    rel_path,
                    f"Llamada ActiveX GUI '{label}' ({m.group(0)}) prohibida en modo headless.",
                    line=line_number_at(content, m.start()),
                )
            )

    # Uses vl-* without (vl-load-com)
    uses_vl = bool(
        re.search(
            rf"{LISP_TOKEN_DELIM_LEFT}vl-(?!load-com\b)[a-zA-Z0-9_\-\*\?\>]+{LISP_TOKEN_DELIM_RIGHT}",
            masked_target,
            re.IGNORECASE,
        )
    )
    has_vl_load = bool(re.search(r"\(\s*vl-load-com\s*\)", masked_target, re.IGNORECASE))
    if uses_vl and not has_vl_load:
        findings.append(
            make_finding(
                "MEDIO",
                "autolisp",
                "missing_vl_load_com",
                repo_label,
                rel_path,
                "Usa funciones vl-* sin declarar (vl-load-com) al inicio del módulo.",
            )
        )

    # Error handler check
    handlers = _find_error_handlers(content, defuns)
    for h in handlers:
        if not h["localized"]:
            findings.append(
                make_finding(
                    "CRITICO",
                    "autolisp",
                    "global_error_handler_override",
                    repo_label,
                    rel_path,
                    f"Redefinición global de *error* en línea {h['line']} sin localizarlo en '/ *error*' (sobrescribe guardia MCP *mcp_err_flag*).",
                    line=h["line"],
                )
            )

    # Interactive c:* commands inside headless library
    interactive_cmds = [d for d in defuns if d["is_command"]]
    if not is_dual_mode and interactive_cmds:
        cmd_names = ", ".join(d["name"] for d in interactive_cmds)
        findings.append(
            make_finding(
                "MEJORA",
                "autolisp",
                "interactive_command_in_agent_lib",
                repo_label,
                rel_path,
                f"Módulo headless incluye comando(s) interactivo(s) {cmd_names}; evaluar separar lógica pura de comandos de Usuario_directo/.",
                line=interactive_cmds[0]["line"],
                details={"commands": [d["name"] for d in interactive_cmds]},
            )
        )

    # FILEDIA restoration
    if _check_filedia_hygiene(scan_target):
        findings.append(
            make_finding(
                "CRITICO",
                "autolisp",
                "filedia_not_restored",
                repo_label,
                rel_path,
                'Ejecuta (setvar "FILEDIA" 0) sin restaurar (setvar "FILEDIA" 1).',
            )
        )

    # Model space entmake guard
    ms_gap = _check_entmake_model_space(masked_target, scan_target)
    if ms_gap is not None:
        findings.append(
            make_finding(
                "MEDIO",
                "autolisp",
                "missing_model_space_guard",
                repo_label,
                rel_path,
                f"Crea entidades por entmake ({', '.join(ms_gap['entity_types'])}) sin guardia explícita de Espacio Modelo: falta {' y '.join(ms_gap['missing'])}.",
                details=ms_gap,
            )
        )

    inventory = {
        "file": file_path.name,
        "path": rel_path,
        "repo": repo_label,
        "encoding": encoding,
        "lines": content.count("\n") + 1,
        "bytes": file_path.stat().st_size,
        "sha256": sha256_file(file_path),
        "is_dual_mode": is_dual_mode,
        "defuns": [
            {
                "name": d["name"],
                "args": d["args"],
                "is_command": d["is_command"],
                "line": d["line"],
                "has_local_error": d["has_local_error"],
            }
            for d in defuns
        ],
    }
    return inventory, findings


def audit_user_lisp(
    file_path: Path,
    rel_path: str,
    is_dual_mode: bool,
    active_rules: Dict[str, Any],
    allowed_roots: Sequence[Path],
    repo_label: str = REPO_LISP_LIB,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """
    Audits a Usuario_directo AutoLISP file with GUI-friendly rules.
    If is_dual_mode=True (loaded headless by a Skill), also enforces headless rules.
    """
    if is_dual_mode:
        return audit_agent_lisp(
            file_path, repo_label, rel_path, active_rules, allowed_roots, is_dual_mode=True
        )

    content, encoding = read_lisp_file(file_path)
    findings: List[Dict[str, Any]] = []
    struct_errors = validate_lisp_structure(content)
    for err in struct_errors:
        findings.append(
            make_finding("CRITICO", "autolisp", "lisp_syntax_balance", repo_label, rel_path, err)
        )

    defuns = extract_lisp_defuns(content) if not struct_errors else []
    scan_target = strip_lisp_comments(content, mask_strings=False)

    if _check_filedia_hygiene(scan_target):
        findings.append(
            make_finding(
                "CRITICO",
                "autolisp",
                "filedia_not_restored",
                repo_label,
                rel_path,
                'Ejecuta (setvar "FILEDIA" 0) sin restaurar (setvar "FILEDIA" 1).',
            )
        )

    for h in _find_error_handlers(content, defuns):
        if not h["localized"] and not h["has_save_restore"]:
            findings.append(
                make_finding(
                    "MEDIO",
                    "autolisp",
                    "gui_global_error_handler",
                    repo_label,
                    rel_path,
                    f"Redefine *error* en línea {h['line']} sin localizarlo en '/ *error*' ni guardar/restaurar el handler previo.",
                    line=h["line"],
                )
            )

    inventory = {
        "file": file_path.name,
        "path": rel_path,
        "repo": repo_label,
        "encoding": encoding,
        "lines": content.count("\n") + 1,
        "bytes": file_path.stat().st_size,
        "sha256": sha256_file(file_path),
        "is_dual_mode": False,
        "defuns": [
            {
                "name": d["name"],
                "args": d["args"],
                "is_command": d["is_command"],
                "line": d["line"],
                "has_local_error": d["has_local_error"],
            }
            for d in defuns
        ],
    }
    return inventory, findings


def _split_catalog_parts(catalog_text: str) -> Tuple[str, str]:
    """Splits LISP LISTA DE COMANDOS.txt into Parte 1 (quick index) and Parte 2 (detailed guide)."""
    m2 = re.search(r"PARTE\s+2\s*:", catalog_text, re.IGNORECASE)
    if m2:
        return catalog_text[: m2.start()], catalog_text[m2.start() :]
    return catalog_text, catalog_text


def _find_dual_mode_user_files(agent_root: Path) -> Set[str]:
    """Identifies Usuario_directo/*.lsp files loaded headless inside Skills."""
    skills_dir = agent_root / ".agents" / "skills"
    dual: Set[str] = set()
    if not skills_dir.is_dir():
        return dual
    pat = re.compile(r'\(\s*load\s+"Usuario_directo/([^"]+\.lsp)"', re.IGNORECASE)
    for skill_md in skills_dir.glob("*/SKILL.md"):
        text = read_text_file(skill_md)
        for m in pat.finditer(text):
            dual.add(m.group(1).lower())
    return dual


def _parse_yaml_frontmatter(text: str) -> Tuple[Optional[Dict[str, str]], List[str]]:
    """Minimal YAML frontmatter parser for SKILL.md (name + description)."""
    errors: List[str] = []
    if not text.startswith("---"):
        return None, ["Falta bloque frontmatter YAML ('---')."]
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, ["Frontmatter YAML sin cierre '---'."]
    meta: Dict[str, str] = {}
    for line in parts[1].splitlines():
        line_s = line.strip()
        if not line_s or line_s.startswith("#"):
            continue
        if ":" in line_s:
            k, v = line_s.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    if "name" not in meta or not meta["name"]:
        errors.append("Frontmatter sin campo 'name'.")
    if "description" not in meta or not meta["description"]:
        errors.append("Frontmatter sin campo 'description'.")
    return meta, errors


def audit_cross_references(
    agent_root: Path,
    lisp_root: Path,
    agent_inv: List[Dict[str, Any]],
    user_inv: List[Dict[str, Any]],
    core_modules: Set[str],
    is_single_repo: bool,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Suite D: LISP <-> Skills <-> Catalog traceability + helper duplication."""
    findings: List[Dict[str, Any]] = []
    skills_dir = agent_root / ".agents" / "skills"
    skill_texts: Dict[str, str] = {}
    if skills_dir.is_dir():
        for smd in sorted(skills_dir.glob("*/SKILL.md")):
            skill_texts[smd.parent.name] = read_text_file(smd)
    all_skills_blob = "\n".join(skill_texts.values())
    all_skills_lower = all_skills_blob.lower()

    # Map existing .lsp/.vlx files across trusted locations
    existing_lsp_lower: Set[str] = set()
    for d in (
        lisp_root / "Agente",
        lisp_root / "Usuario_directo",
        lisp_root,
        agent_root / "lisp-library",
    ):
        if d.is_dir():
            for p in d.iterdir():
                if p.is_file() and p.suffix.lower() in (".lsp", ".vlx"):
                    existing_lsp_lower.add(p.name.lower())
    if skills_dir.is_dir():
        for p in skills_dir.glob("*/scripts/*.lsp"):
            existing_lsp_lower.add(p.name.lower())

    # 1. Orphan Agente/*.lsp (except MCP core modules tracked by duplicate check)
    orphan_agent: List[str] = []
    for item in agent_inv:
        if item["repo"] != REPO_LISP_LIB or not item["path"].startswith("Agente/"):
            continue
        fname = item["file"]
        if fname.lower() in core_modules:
            continue
        if fname.lower() not in all_skills_lower:
            orphan_agent.append(fname)
            findings.append(
                make_finding(
                    "MEDIO",
                    "traceability",
                    "orphan_agent_lisp",
                    REPO_LISP_LIB,
                    item["path"],
                    f"La rutina '{fname}' en Agente/ no está referenciada en ninguna Skill de .agents/skills/.",
                )
            )

    # 2. Usuario_directo files & commands vs LISP LISTA DE COMANDOS.txt
    catalog_path = lisp_root / "LISP LISTA DE COMANDOS.txt"
    user_dir = lisp_root / "Usuario_directo"
    user_files = (
        [p for p in sorted(user_dir.iterdir()) if p.is_file() and p.suffix.lower() in (".lsp", ".vlx")]
        if user_dir.is_dir()
        else []
    )
    should_check_catalog = bool(user_files) or catalog_path.is_file()

    missing_files_in_catalog: List[str] = []
    missing_cmds_in_catalog: List[str] = []
    if should_check_catalog:
        catalog_text = read_text_file(catalog_path) if catalog_path.is_file() else ""
        part1, part2 = _split_catalog_parts(catalog_text)
        part1_l = part1.lower()
        part2_l = part2.lower()
        catalog_l = catalog_text.lower()

        for p in user_files:
            name_l = p.name.lower()
            stem_l = p.stem.lower()
            if name_l not in catalog_l:
                missing_files_in_catalog.append(p.name)
                findings.append(
                    make_finding(
                        "MEDIO",
                        "traceability",
                        "missing_in_catalog",
                        REPO_LISP_LIB,
                        f"Usuario_directo/{p.name}",
                        f"El archivo '{p.name}' de Usuario_directo/ no figura en LISP LISTA DE COMANDOS.txt.",
                        details={"stem_mentioned": stem_l in catalog_l},
                    )
                )

        for item in user_inv:
            for df in item["defuns"]:
                if not df["is_command"]:
                    continue
                cmd = df["name"][2:]
                cmd_pat = re.compile(rf"(?<![a-zA-Z0-9_\-]){re.escape(cmd)}(?![a-zA-Z0-9_\-])", re.IGNORECASE)
                in_p1 = bool(cmd_pat.search(part1_l))
                in_p2 = bool(cmd_pat.search(part2_l))
                if not in_p1 or not in_p2:
                    missing_in = []
                    if not in_p1:
                        missing_in.append("Parte 1 (Índice)")
                    if not in_p2:
                        missing_in.append("Parte 2 (Guía)")
                    missing_cmds_in_catalog.append(f"{cmd} ({item['file']})")
                    findings.append(
                        make_finding(
                            "MEDIO",
                            "traceability",
                            "missing_command_in_catalog",
                            REPO_LISP_LIB,
                            item["path"],
                            f"Comando interactivo '{cmd}' (en {item['file']}) falta en {' y '.join(missing_in)} de LISP LISTA DE COMANDOS.txt.",
                            line=df["line"],
                        )
                    )

    # 3. Broken .lsp references in SKILL.md
    lsp_ref_re = re.compile(
        r'(?:`|\")([A-Za-z0-9_\-./\\ ]+\.(?:lsp|vlx))(?:`|\")',
        re.IGNORECASE,
    )
    broken_lsp_refs: List[str] = []
    for skill_name, text in skill_texts.items():
        seen_in_skill: Set[str] = set()
        for m in lsp_ref_re.finditer(text):
            raw_ref = m.group(1).strip()
            if any(ch in raw_ref for ch in ("<", ">", "*", "{", "}")):
                continue
            base = raw_ref.replace("\\", "/").split("/")[-1]
            if not base or base.lower() in seen_in_skill:
                continue
            seen_in_skill.add(base.lower())
            if base.lower() not in existing_lsp_lower:
                broken_lsp_refs.append(f"{skill_name}:{base}")
                findings.append(
                    make_finding(
                        "CRITICO",
                        "traceability",
                        "broken_skill_lisp_ref",
                        REPO_AGENT,
                        f".agents/skills/{skill_name}/SKILL.md",
                        f"La Skill '{skill_name}' referencia '{raw_ref}', pero el archivo no existe en lisp_library ni en agent_repo.",
                        line=line_number_at(text, m.start()),
                    )
                )

    # 4. Broken qualified AutoLISP function names in Skills
    all_defun_names_lower: Set[str] = set()
    for item in agent_inv + user_inv:
        for df in item["defuns"]:
            all_defun_names_lower.add(df["name"].lower())
    if skills_dir.is_dir():
        for sp in skills_dir.glob("*/scripts/*.lsp"):
            sc, _ = read_lisp_file(sp)
            for df in extract_lisp_defuns(sc):
                all_defun_names_lower.add(df["name"].lower())

    fn_prefix_pat = "|".join(re.escape(p) for p in KNOWN_QUALIFIED_PREFIXES)
    qualified_fn_re = re.compile(rf"`((?:{fn_prefix_pat})[A-Za-z0-9_\-:>\?]+)`", re.IGNORECASE)
    for skill_name, text in skill_texts.items():
        seen_fn: Set[str] = set()
        for m in qualified_fn_re.finditer(text):
            fn = m.group(1)
            if any(ch in fn for ch in ("<", ">", "*", " ")):
                continue
            if fn.endswith((":", "-")):
                continue
            fn_l = fn.lower()
            if fn_l in seen_fn:
                continue
            seen_fn.add(fn_l)
            if fn_l not in all_defun_names_lower:
                findings.append(
                    make_finding(
                        "MEDIO",
                        "traceability",
                        "broken_skill_fn_ref",
                        REPO_AGENT,
                        f".agents/skills/{skill_name}/SKILL.md",
                        f"La Skill '{skill_name}' menciona la función '{fn}', que no existe como (defun ...) en las bibliotecas auditadas.",
                        line=line_number_at(text, m.start()),
                    )
                )

    # 5. Legacy split-repo paths (lisp-library/Agente or lisp-library/Usuario_directo)
    # Only flagged in split-repo mode; in single-repo mode those subpaths are canonical.
    if not is_single_repo:
        legacy_re = re.compile(r"lisp-library[/\\](?:Agente|Usuario_directo)\b", re.IGNORECASE)
        legacy_targets: List[Tuple[str, Path]] = []
        for skill_name in skill_texts:
            legacy_targets.append((REPO_AGENT, skills_dir / skill_name / "SKILL.md"))
        for rel in ("MEMORY.md", "AGENTS.md"):
            p = agent_root / rel
            if p.is_file():
                legacy_targets.append((REPO_AGENT, p))
        lib_readme = lisp_root / "README.md"
        if lib_readme.is_file():
            legacy_targets.append((REPO_LISP_LIB, lib_readme))

        for repo_label, fpath in legacy_targets:
            text = read_text_file(fpath)
            rel_p = str(fpath.relative_to(agent_root if repo_label == REPO_AGENT else lisp_root)).replace("\\", "/")
            for m in legacy_re.finditer(text):
                findings.append(
                    make_finding(
                        "MEDIO",
                        "traceability",
                        "legacy_lisp_library_path",
                        repo_label,
                        rel_p,
                        f"Referencia a ruta legacy '{m.group(0)}' en modo split-repo (usar la ruta de lisp_library externa).",
                        line=line_number_at(text, m.start()),
                    )
                )

    # 6. Helper duplication clusters across Agente/*.lsp
    clusters: Dict[str, List[str]] = {}
    for cluster_name, pat_str in HELPER_CLUSTERS:
        rx = re.compile(pat_str, re.IGNORECASE)
        hits: Set[str] = set()
        for item in agent_inv:
            if item["repo"] != REPO_LISP_LIB:
                continue
            for df in item["defuns"]:
                if rx.search(df["name"]):
                    hits.add(f"{item['file']}:{df['name']}")
        files_hit = sorted({h.split(":", 1)[0] for h in hits})
        if len(files_hit) >= 2:
            clusters[cluster_name] = sorted(hits)
            findings.append(
                make_finding(
                    "MEJORA",
                    "autolisp",
                    "duplicated_agent_helpers",
                    REPO_LISP_LIB,
                    "Agente/",
                    f"Helper duplicado '{cluster_name}' en {len(files_hit)} módulos: {', '.join(files_hit)}.",
                    details={"cluster": cluster_name, "occurrences": sorted(hits)},
                )
            )

    metrics = {
        "orphan_agent_lisp_count": len(orphan_agent),
        "missing_files_in_catalog_count": len(missing_files_in_catalog),
        "missing_cmds_in_catalog_count": len(missing_cmds_in_catalog),
        "broken_skill_lisp_ref_count": len(broken_lsp_refs),
        "duplicated_helper_clusters": clusters,
    }
    return findings, metrics


def _git_repo_info(repo_path: Path, days: int) -> Dict[str, Any]:
    """Collects read-only git metadata and recent commits for a repository."""
    if not (repo_path / ".git").exists():
        return {"exists": False}
    info: Dict[str, Any] = {"exists": True}
    cmds = {
        "branch": ["rev-parse", "--abbrev-ref", "HEAD"],
        "head": ["rev-parse", "--short", "HEAD"],
        "status_short": ["status", "--porcelain"],
        "recent_commits": ["log", f"--since={days} days ago", "--oneline", "-n", "30"],
    }
    for key, args in cmds.items():
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_path)] + args,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            out = proc.stdout.strip()
            if key == "recent_commits":
                info[key] = [line for line in out.splitlines() if line.strip()]
            elif key == "status_short":
                info["dirty"] = bool(out)
                info["dirty_lines"] = out.splitlines() if out else []
            else:
                info[key] = out
        except Exception as exc:  # pragma: no cover
            info[key] = f"<error: {exc}>"
    return info


def audit_repo_hygiene(
    agent_root: Path,
    lisp_root: Path,
    days: int,
    core_modules: Set[str],
    is_single_repo: bool,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Suite E: MEMORY.md cap, SKILL.md metrics, duplicates, AGENTS.md links, curator-memory, README, git."""
    findings: List[Dict[str, Any]] = []

    # 1. MEMORY.md size & Section 3 index check
    memory_path = agent_root / "MEMORY.md"
    memory_bytes = 0
    memory_text = ""
    if memory_path.is_file():
        memory_bytes = memory_path.stat().st_size
        memory_text = read_text_file(memory_path)
        if memory_bytes > MEMORY_LIMIT_BYTES:
            findings.append(
                make_finding(
                    "CRITICO",
                    "skills_memory",
                    "memory_exceeds_limit",
                    REPO_AGENT,
                    "MEMORY.md",
                    f"MEMORY.md supera el límite estricto de 20 KB ({memory_bytes} bytes > {MEMORY_LIMIT_BYTES}).",
                )
            )
        elif memory_bytes > MEMORY_WARN_BYTES:
            findings.append(
                make_finding(
                    "MEDIO",
                    "skills_memory",
                    "memory_near_limit",
                    REPO_AGENT,
                    "MEMORY.md",
                    f"MEMORY.md está próximo al límite de 20 KB ({memory_bytes} bytes / {MEMORY_LIMIT_BYTES}).",
                )
            )

    # 2. Skills metrics & YAML frontmatter
    skills_dir = agent_root / ".agents" / "skills"
    skill_metrics: List[Dict[str, Any]] = []
    skill_names_existing: Set[str] = set()
    if skills_dir.is_dir():
        for smd in sorted(skills_dir.glob("*/SKILL.md")):
            dir_name = smd.parent.name
            skill_names_existing.add(dir_name)
            stext = read_text_file(smd)
            sbytes = smd.stat().st_size
            slines = stext.count("\n") + 1
            est_tokens = sbytes // 4
            meta, fm_errors = _parse_yaml_frontmatter(stext)
            for err in fm_errors:
                findings.append(
                    make_finding(
                        "MEDIO",
                        "skills_memory",
                        "skill_frontmatter_invalid",
                        REPO_AGENT,
                        f".agents/skills/{dir_name}/SKILL.md",
                        err,
                    )
                )
            if meta and meta.get("name") and meta["name"] != dir_name:
                findings.append(
                    make_finding(
                        "MEDIO",
                        "skills_memory",
                        "skill_name_mismatch",
                        REPO_AGENT,
                        f".agents/skills/{dir_name}/SKILL.md",
                        f"El campo 'name' ({meta['name']}) no coincide con el nombre de carpeta ({dir_name}).",
                    )
                )
            if sbytes > SKILL_MEDIUM_BYTES:
                findings.append(
                    make_finding(
                        "MEDIO",
                        "skills_memory",
                        "skill_very_large",
                        REPO_AGENT,
                        f".agents/skills/{dir_name}/SKILL.md",
                        f"Skill extensa ({sbytes} bytes, ~{est_tokens} tokens); candidata prioritaria a modularización/compactación.",
                    )
                )
            elif sbytes > SKILL_WARN_BYTES:
                findings.append(
                    make_finding(
                        "MEJORA",
                        "skills_memory",
                        "skill_large",
                        REPO_AGENT,
                        f".agents/skills/{dir_name}/SKILL.md",
                        f"Skill grande ({sbytes} bytes, ~{est_tokens} tokens); evaluar optimización de tokens.",
                    )
                )
            skill_metrics.append({
                "name": dir_name,
                "lines": slines,
                "bytes": sbytes,
                "estimated_tokens": est_tokens,
            })

    # Verify MEMORY.md Section 3 listed skills exist
    sec3_m = re.search(r"##\s*3\..*", memory_text, re.DOTALL)
    if sec3_m:
        for line in sec3_m.group(0).splitlines():
            bm = re.match(r"^\s*-\s*`([a-z0-9\-]+)`\s*:", line)
            if bm:
                sname = bm.group(1)
                if sname not in skill_names_existing:
                    findings.append(
                        make_finding(
                            "MEDIO",
                            "traceability",
                            "memory_missing_skill",
                            REPO_AGENT,
                            "MEMORY.md",
                            f"MEMORY.md Sección 3 lista la skill '{sname}', pero no existe .agents/skills/{sname}/SKILL.md.",
                        )
                    )

    # 3. Duplicates between <agent-root>/lisp-library/ and <lisp-root>/Agente/
    mcp_lib_dir = agent_root / "lisp-library"
    lib_agente_dir = lisp_root / "Agente"
    duplicates: List[Dict[str, Any]] = []
    if mcp_lib_dir.is_dir() and lib_agente_dir.is_dir():
        for lp in sorted(mcp_lib_dir.glob("*.lsp")):
            bp = lib_agente_dir / lp.name
            if bp.is_file() and lp.resolve() != bp.resolve():
                h1 = sha256_file(lp)
                h2 = sha256_file(bp)
                identical = h1 == h2
                duplicates.append({
                    "file": lp.name,
                    "identical": identical,
                    "is_mcp_core": lp.name.lower() in core_modules,
                    "sha256_agent_repo": h1,
                    "sha256_lisp_library": h2,
                })
                if not identical:
                    findings.append(
                        make_finding(
                            "CRITICO",
                            "hygiene",
                            "diverged_duplicate_lisp",
                            REPO_AGENT,
                            f"lisp-library/{lp.name}",
                            f"'{lp.name}' existe en lisp-library/ y Agente/ con contenido DIVERGENTE (riesgo de shadowing).",
                        )
                    )
                else:
                    findings.append(
                        make_finding(
                            "MEDIO",
                            "hygiene",
                            "duplicate_mcp_core_module" if lp.name.lower() in core_modules else "duplicate_lisp_file",
                            REPO_LISP_LIB,
                            f"Agente/{lp.name}",
                            f"'{lp.name}' está duplicado de forma idéntica entre lisp-library/ y Agente/ (viola fuente única de verdad).",
                        )
                    )

    # 4. AGENTS.md relative file references
    agents_md = agent_root / "AGENTS.md"
    if agents_md.is_file():
        atext = read_text_file(agents_md)
        rel_ref_re = re.compile(r"`((?:\.agents|lisp-library)/[A-Za-z0-9_\-./]+\.(?:md|lsp|py))`")
        seen_refs: Set[str] = set()
        for m in rel_ref_re.finditer(atext):
            rpath = m.group(1)
            if rpath in seen_refs or any(c in rpath for c in ("<", ">", "*")):
                continue
            seen_refs.add(rpath)
            if not (agent_root / rpath).exists():
                findings.append(
                    make_finding(
                        "MEDIO",
                        "hygiene",
                        "agents_md_broken_path",
                        REPO_AGENT,
                        "AGENTS.md",
                        f"AGENTS.md referencia '{rpath}', pero el archivo no existe en el repositorio.",
                        line=line_number_at(atext, m.start()),
                    )
                )

    # 5. curator-memory.md size & duplicate Lección numbering
    curator_path = agent_root / ".agents" / "rules" / "curator-memory.md"
    curator_bytes = 0
    dup_lessons: List[int] = []
    if curator_path.is_file():
        curator_bytes = curator_path.stat().st_size
        ctext = read_text_file(curator_path)
        if curator_bytes > CURATOR_MEMORY_WARN_BYTES:
            findings.append(
                make_finding(
                    "MEJORA",
                    "skills_memory",
                    "curator_memory_large",
                    REPO_AGENT,
                    ".agents/rules/curator-memory.md",
                    f"curator-memory.md alcanzó {curator_bytes} bytes; conviene consolidar lecciones históricas superadas.",
                )
            )
        counts: Dict[int, int] = {}
        for m in re.finditer(r"^\s*-\s*\*Lección\s+(\d+)\b", ctext, re.MULTILINE):
            num = int(m.group(1))
            counts[num] = counts.get(num, 0) + 1
        dup_lessons = sorted(k for k, v in counts.items() if v > 1)
        if dup_lessons:
            findings.append(
                make_finding(
                    "MEJORA",
                    "skills_memory",
                    "curator_memory_dup_lesson",
                    REPO_AGENT,
                    ".agents/rules/curator-memory.md",
                    f"Numeración duplicada de lecciones en curator-memory.md: {', '.join(f'Lección {n}' for n in dup_lessons)}.",
                )
            )

    # 6. External lisp_library/README.md stale mirror mention (split-repo only)
    if not is_single_repo:
        lib_readme = lisp_root / "README.md"
        if lib_readme.is_file():
            rtext = read_text_file(lib_readme)
            if re.search(r"espejo\s+interno|internal\s+mirror", rtext, re.IGNORECASE):
                findings.append(
                    make_finding(
                        "MEDIO",
                        "hygiene",
                        "stale_readme_mirror_ref",
                        REPO_LISP_LIB,
                        "README.md",
                        "lisp_library/README.md aún describe un espejo interno obsoleto en modo split-repo.",
                    )
                )

    # 7. Git metadata
    git_agent = _git_repo_info(agent_root, days)
    git_lib: Dict[str, Any] = (
        {"exists": False, "same_as_agent_repo": True}
        if is_single_repo
        else _git_repo_info(lisp_root, days)
    )

    metrics = {
        "memory_bytes": memory_bytes,
        "memory_limit_bytes": MEMORY_LIMIT_BYTES,
        "curator_memory_bytes": curator_bytes,
        "curator_duplicate_lessons": dup_lessons,
        "skills_count": len(skill_metrics),
        "skills_total_bytes": sum(s["bytes"] for s in skill_metrics),
        "skills_total_estimated_tokens": sum(s["estimated_tokens"] for s in skill_metrics),
        "skills": skill_metrics,
        "mcp_core_duplicates": duplicates,
        "git": {
            REPO_AGENT: git_agent,
            REPO_LISP_LIB: git_lib,
        },
    }
    return findings, metrics


def run_full_audit(
    agent_root: Path,
    lisp_root: Path,
    days: int = 7,
) -> Dict[str, Any]:
    """Runs all 5 deterministic audit suites and returns a structured report dict."""
    agent_root = agent_root.resolve()
    lisp_root = lisp_root.resolve()
    is_single_repo = lisp_root == (agent_root / "lisp-library").resolve()
    findings: List[Dict[str, Any]] = []

    # Suite A: AST sync with mcp-autocad/server.py
    server_py = agent_root / "mcp-autocad" / "server.py"
    cb_sync = extract_server_circuit_breaker_constants(server_py)
    active_rules = cb_sync["active_rules"]
    core_modules: Set[str] = {m.lower() for m in active_rules["_MCP_CORE_MODULES"]}

    for err in cb_sync["parse_errors"]:
        findings.append(
            make_finding("CRITICO", "circuit_breaker", "server_ast_parse_error", REPO_AGENT, "mcp-autocad/server.py", err)
        )
    for d in cb_sync["drift"]:
        findings.append(
            make_finding(
                "CRITICO",
                "circuit_breaker",
                "circuit_breaker_drift",
                REPO_AGENT,
                "mcp-autocad/server.py",
                f"Drift detectado en '{d['constant']}' respecto al snapshot de audit_biblioteca_skills.py (agregados={d['added_in_server']}, removidos={d['removed_in_server']}).",
                details=d,
            )
        )

    allowed_roots_raw = [
        lisp_root,
        agent_root / "lisp-library",
        agent_root / ".agents" / "skills",
    ]
    allowed_roots: List[Path] = []
    seen_roots: Set[Path] = set()
    for r in allowed_roots_raw:
        rr = r.resolve()
        if rr not in seen_roots:
            seen_roots.add(rr)
            allowed_roots.append(rr)

    dual_mode_user_files = _find_dual_mode_user_files(agent_root)

    # Suite B: Agente/ + <agent-root>/lisp-library/ (deduplicated by resolved path)
    agent_inv: List[Dict[str, Any]] = []
    scanned_paths: Set[Path] = set()

    lib_agente_dir = lisp_root / "Agente"
    if lib_agente_dir.is_dir():
        for lp in sorted(lib_agente_dir.glob("*.lsp")):
            rp = lp.resolve()
            if rp in scanned_paths:
                continue
            scanned_paths.add(rp)
            inv, fnds = audit_agent_lisp(lp, REPO_LISP_LIB, f"Agente/{lp.name}", active_rules, allowed_roots)
            agent_inv.append(inv)
            findings.extend(fnds)

    mcp_lib_dir = agent_root / "lisp-library"
    if mcp_lib_dir.is_dir():
        for lp in sorted(mcp_lib_dir.glob("*.lsp")):
            rp = lp.resolve()
            if rp in scanned_paths:
                continue
            scanned_paths.add(rp)
            inv, fnds = audit_agent_lisp(lp, REPO_AGENT, f"lisp-library/{lp.name}", active_rules, allowed_roots)
            agent_inv.append(inv)
            findings.extend(fnds)

    # Suite C: Usuario_directo/
    user_inv: List[Dict[str, Any]] = []
    user_dir = lisp_root / "Usuario_directo"
    if user_dir.is_dir():
        for lp in sorted(user_dir.iterdir()):
            if not lp.is_file() or lp.suffix.lower() != ".lsp":
                continue
            rp = lp.resolve()
            if rp in scanned_paths:
                continue
            scanned_paths.add(rp)
            is_dual = lp.name.lower() in dual_mode_user_files
            inv, fnds = audit_user_lisp(lp, f"Usuario_directo/{lp.name}", is_dual, active_rules, allowed_roots)
            user_inv.append(inv)
            findings.extend(fnds)

    # Suite D: Cross-references
    xref_findings, xref_metrics = audit_cross_references(
        agent_root, lisp_root, agent_inv, user_inv, core_modules, is_single_repo=is_single_repo
    )
    findings.extend(xref_findings)

    # Suite E: Repo hygiene
    hyg_findings, hyg_metrics = audit_repo_hygiene(
        agent_root, lisp_root, days, core_modules, is_single_repo=is_single_repo
    )
    findings.extend(hyg_findings)

    severity_order = {"CRITICO": 0, "MEDIO": 1, "MEJORA": 2}
    findings.sort(key=lambda f: (severity_order.get(f["severity"], 9), f["axis"], f["repo"], f["path"], f["code"]))

    counts = {"CRITICO": 0, "MEDIO": 0, "MEJORA": 0}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "agent_root_path": str(agent_root),
        "lisp_root_path": str(lisp_root),
        "layout_mode": "single_repo" if is_single_repo else "split_repo",
        "days_window": days,
        "circuit_breaker_sync": {
            "server_found": cb_sync["server_found"],
            "drift_count": len(cb_sync["drift"]),
            "parse_error_count": len(cb_sync["parse_errors"]),
        },
        "counts": {
            "total": len(findings),
            "CRITICO": counts["CRITICO"],
            "MEDIO": counts["MEDIO"],
            "MEJORA": counts["MEJORA"],
        },
        "inventory": {
            "agent_lib_lsp_count": sum(1 for x in agent_inv if x["repo"] == REPO_LISP_LIB),
            "mcp_core_lsp_count": sum(1 for x in agent_inv if x["repo"] == REPO_AGENT),
            "user_direct_lsp_count": len(user_inv),
            "dual_mode_user_files": sorted(dual_mode_user_files),
            "agent_lib_files": [x["file"] for x in agent_inv if x["repo"] == REPO_LISP_LIB],
            "user_direct_files": [x["file"] for x in user_inv],
        },
        "metrics": {
            "traceability": xref_metrics,
            "hygiene": hyg_metrics,
        },
        "findings": findings,
    }


def render_markdown(report: Dict[str, Any]) -> str:
    """Renders a concise Markdown summary of the deterministic audit report."""
    c = report["counts"]
    lines = [
        "# Auditoría Determinística de Biblioteca AutoLISP & Skills",
        f"- **Fecha (UTC):** `{report['generated_at_utc']}`",
        f"- **Modo de estructura:** `{report['layout_mode']}`",
        f"- **Hallazgos:** {c['total']} total (`CRITICO`: {c['CRITICO']}, `MEDIO`: {c['MEDIO']}, `MEJORA`: {c['MEJORA']})",
        f"- **MEMORY.md:** {report['metrics']['hygiene']['memory_bytes']} / {MEMORY_LIMIT_BYTES} bytes",
        f"- **Skills:** {report['metrics']['hygiene']['skills_count']} ({report['metrics']['hygiene']['skills_total_bytes']} bytes, ~{report['metrics']['hygiene']['skills_total_estimated_tokens']} tokens)",
        "",
        "| Severidad | Eje | Código | Repo / Archivo | Resumen |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for f in report["findings"]:
        loc = f"{f['repo']}/{f['path']}"
        if "line" in f:
            loc += f":{f['line']}"
        summary = f["summary"].replace("|", "\\|")
        lines.append(f"| **{f['severity']}** | `{f['axis']}` | `{f['code']}` | `{loc}` | {summary} |")
    if not report["findings"]:
        lines.append("| OK | - | - | - | Sin hallazgos determinísticos. |")
    return "\n".join(lines) + "\n"


def _resolve_default_lisp_root(agent_root: Path) -> Path:
    """
    Returns the first existing valid directory from ACAD_EXTRA_LISP_DIRS if set,
    otherwise falls back to <agent_root>/lisp-library.
    """
    extra = os.environ.get("ACAD_EXTRA_LISP_DIRS", "")
    if extra:
        for entry in re.split(r"[;,]", extra):
            entry = entry.strip()
            if not entry:
                continue
            try:
                cand = Path(entry)
                if cand.exists() and cand.is_dir():
                    return cand.resolve()
            except OSError:
                continue
    return (agent_root / "lisp-library").resolve()


def _detect_default_repo_roots() -> Tuple[Path, Path]:
    script_dir = Path(__file__).resolve().parent
    # .agents/skills/cad-biblioteca-auditor/scripts -> agent root is 4 parents up
    agent_root = script_dir.parents[3]
    lisp_root = _resolve_default_lisp_root(agent_root)
    return agent_root, lisp_root


def main(argv: Optional[Sequence[str]] = None) -> int:
    default_agent, _ = _detect_default_repo_roots()
    parser = argparse.ArgumentParser(description="Auditor determinístico de biblioteca AutoLISP y Skills.")
    parser.add_argument("--agent-root", type=Path, default=default_agent, help="Ruta raíz al repositorio del agente.")
    parser.add_argument(
        "--lisp-root",
        type=Path,
        default=None,
        help="Ruta raíz a la biblioteca AutoLISP (por defecto ACAD_EXTRA_LISP_DIRS o <agent-root>/lisp-library).",
    )
    parser.add_argument("--days", type=int, default=7, help="Ventana de días para git log.")
    parser.add_argument("--json", action="store_true", help="Emitir salida JSON estructurada.")
    parser.add_argument("--markdown", action="store_true", help="Emitir salida en tabla Markdown.")
    args = parser.parse_args(argv)

    agent_root = args.agent_root.resolve()
    lisp_root = args.lisp_root.resolve() if args.lisp_root is not None else _resolve_default_lisp_root(agent_root)

    report = run_full_audit(agent_root, lisp_root, days=args.days)
    if args.markdown and not args.json:
        sys.stdout.write(render_markdown(report))
    else:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
