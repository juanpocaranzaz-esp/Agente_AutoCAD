@echo off
setlocal enabledelayedexpansion
echo =========================================================================
echo   Instalador Local - Agente AutoCAD 2021 v2.0.0
echo =========================================================================

pushd "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creando entorno virtual Python .venv...
    python -m venv .venv 2>nul || py -m venv .venv
) else (
    echo [1/4] Entorno virtual .venv ya existe.
)

echo [2/4] Instalando librerias del servidor MCP...
".venv\Scripts\pip.exe" install --upgrade pip 2>nul || echo     (Aviso: pip upgrade omitido o sin conexion)
".venv\Scripts\pip.exe" install -r requirements.txt

if not exist "mcp-autocad\temp" mkdir "mcp-autocad\temp"
if not exist "mcp-autocad\logs" mkdir "mcp-autocad\logs"
if not exist "lisp-library" mkdir "lisp-library"
if not exist "docs" mkdir "docs"
if not exist "scripts" mkdir "scripts"
if not exist ".agents\audits" mkdir ".agents\audits"

echo [3/4] Creando enlaces globales de Skills para Google Antigravity y OpenAI Codex...
set "GEMINI_SKILLS=%USERPROFILE%\.gemini\config\skills"
set "CODEX_SKILLS=%USERPROFILE%\.codex\skills"
if not exist "%GEMINI_SKILLS%" mkdir "%GEMINI_SKILLS%"
if not exist "%CODEX_SKILLS%" mkdir "%CODEX_SKILLS%"

for /D %%S in (".agents\skills\*") do (
    set "SKILL_NAME=%%~nxS"
    if exist "%%S\SKILL.md" (
        if exist "%GEMINI_SKILLS%\!SKILL_NAME!" (
            rmdir "%GEMINI_SKILLS%\!SKILL_NAME!" 2>nul || rmdir /s /q "%GEMINI_SKILLS%\!SKILL_NAME!" 2>nul
        )
        mklink /J "%GEMINI_SKILLS%\!SKILL_NAME!" "%%~fS" 2>nul || xcopy /E /I /Y "%%~fS" "%GEMINI_SKILLS%\!SKILL_NAME!" >nul
        echo     + Vinculada skill global !SKILL_NAME! en Antigravity
        if exist "%CODEX_SKILLS%\!SKILL_NAME!" (
            rmdir "%CODEX_SKILLS%\!SKILL_NAME!" 2>nul || rmdir /s /q "%CODEX_SKILLS%\!SKILL_NAME!" 2>nul
        )
        mklink /J "%CODEX_SKILLS%\!SKILL_NAME!" "%%~fS" 2>nul || xcopy /E /I /Y "%%~fS" "%CODEX_SKILLS%\!SKILL_NAME!" >nul
        echo     + Vinculada skill global !SKILL_NAME! en OpenAI Codex
    )
)

echo [4/4] Verificando accoreconsole de AutoCAD...
set "FOUND_ACCORE="
for %%P in (
    "C:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe"
    "C:\Program Files\Autodesk\AutoCAD 2022\accoreconsole.exe"
    "C:\Program Files\Autodesk\AutoCAD 2023\accoreconsole.exe"
    "C:\Program Files\Autodesk\AutoCAD 2024\accoreconsole.exe"
    "C:\Program Files\Autodesk\AutoCAD 2025\accoreconsole.exe"
    "C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe"
    "D:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe"
    "D:\Program Files\Autodesk\AutoCAD 2022\accoreconsole.exe"
    "D:\Program Files\Autodesk\AutoCAD 2023\accoreconsole.exe"
    "D:\Program Files\Autodesk\AutoCAD 2024\accoreconsole.exe"
    "D:\Program Files\Autodesk\AutoCAD 2025\accoreconsole.exe"
    "D:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe"
) do (
    if not defined FOUND_ACCORE (
        if exist %%P (
            set "FOUND_ACCORE=%%~fP"
        )
    )
)
if defined FOUND_ACCORE (
    echo     OK: accoreconsole.exe detectado en: !FOUND_ACCORE!
) else (
    echo     AVISO: No se encontro accoreconsole en C:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe.
    echo     Verifica la ruta en caso de tener una instalacion personalizada.
)

echo.
echo =========================================================================
echo   Instalacion completada en: %CD%
echo [5/5] Registrando servidor MCP en Antigravity, OpenAI Codex y Claude Desktop...
rem Opcional: definir ACAD_EXTRA_LISP_DIRS externamente si se dispone de biblioteca compartida
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
".venv\Scripts\python.exe" -c "import json, os, pathlib, re; root = pathlib.Path(os.environ.get('SCRIPT_DIR', '.')).resolve(); acad_p = os.environ.get('FOUND_ACCORE', 'C:/Program Files/Autodesk/AutoCAD 2021/accoreconsole.exe').replace('\\', '/'); extra_lisp = os.environ.get('ACAD_EXTRA_LISP_DIRS', ''); srv_env = {'ACAD_CONSOLE_PATH': acad_p, 'AGENTE_ROOT': str(root)}; (srv_env.__setitem__('ACAD_EXTRA_LISP_DIRS', extra_lisp)) if extra_lisp else None; srv_entry = {'command': str(root / '.venv' / 'Scripts' / 'python.exe'), 'args': [str(root / 'mcp-autocad' / 'server.py')], 'env': srv_env}; [((cfg_p := pathlib.Path(os.path.expanduser(cp_rel))), cfg_p.parent.mkdir(parents=True, exist_ok=True), (cfg := json.loads(cfg_p.read_text(encoding='utf-8')) if (cfg_p.exists() and cfg_p.stat().st_size > 0) else {}), (cfg := cfg if isinstance(cfg, dict) else {}), ((cfg.__setitem__('mcpServers', {})) if not isinstance(cfg.get('mcpServers'), dict) else None), cfg['mcpServers'].__setitem__('autocad-2021', srv_entry), cfg_p.write_text(json.dumps(cfg, indent=2), encoding='utf-8'), print('    + Servidor MCP registrado en Antigravity:', cfg_p)) for cp_rel in ['~/.gemini/config/mcp_config.json', '~/.gemini/antigravity/mcp_config.json', '~/.gemini/antigravity-ide/mcp_config.json']]; codex_p = pathlib.Path(os.path.expanduser('~/.codex/config.toml')); codex_p.parent.mkdir(parents=True, exist_ok=True); c_txt = codex_p.read_text(encoding='utf-8') if codex_p.exists() else ''; ev = str(root / '.venv' / 'Scripts' / 'python.exe').replace('\\', '\\\\'); es = str(root / 'mcp-autocad' / 'server.py').replace('\\', '\\\\'); ea = acad_p.replace('/', '\\\\'); er = str(root).replace('\\', '\\\\'); extra_toml = f', ACAD_EXTRA_LISP_DIRS = \"{extra_lisp.replace(chr(92), chr(92)+chr(92))}\"' if extra_lisp else ''; toml_snip = f'\n[mcp_servers.autocad_2021]\ncommand = \"{ev}\"\nargs = [\"{es}\"]\nenv = {{ ACAD_CONSOLE_PATH = \"{ea}\", AGENTE_ROOT = \"{er}\"{extra_toml} }}\n'; c_txt = re.sub(r'(?s)\[mcp_servers\.autocad_2021\].*?(?=(\r?\n\[|\Z))', lambda _: toml_snip.strip(), c_txt) if re.search(r'(?s)\[mcp_servers\.autocad_2021\].*?(?=(\r?\n\[|\Z))', c_txt) else (c_txt + toml_snip); codex_p.write_text(c_txt, encoding='utf-8'); print('    + Servidor MCP registrado en OpenAI Codex:', codex_p); appdata = os.environ.get('APPDATA'); claude_dir = (pathlib.Path(appdata) / 'Claude') if appdata else None; ((claude_p := claude_dir / 'claude_desktop_config.json'), claude_p.parent.mkdir(parents=True, exist_ok=True), (c_cfg := json.loads(claude_p.read_text(encoding='utf-8')) if (claude_p.exists() and claude_p.stat().st_size > 0) else {}), (c_cfg := c_cfg if isinstance(c_cfg, dict) else {}), ((c_cfg.__setitem__('mcpServers', {})) if not isinstance(c_cfg.get('mcpServers'), dict) else None), c_cfg['mcpServers'].__setitem__('autocad-2021', srv_entry), claude_p.write_text(json.dumps(c_cfg, indent=2), encoding='utf-8'), print('    + Servidor MCP registrado en Claude Desktop:', claude_p)) if (claude_dir and claude_dir.parent.exists()) else None"
echo =========================================================================
echo   Instalacion completada en: %CD%
echo.
echo   PROXIMOS PASOS:
echo     1. Reinicia Antigravity (o el programa de IA que uses) para activar
echo        la conexion con AutoCAD.
echo     2. Escribile o decile:
echo        "Quiero configurar mi agente de AutoCAD con el instalador"
echo     Tip: Si no sabes programacion, podes activar el modo llamada (voz)
echo          y hacer la configuracion conversando.
echo =========================================================================
popd
pause
