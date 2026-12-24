# Guía de Contribución

¡Gracias por tu interés en mejorar **Agente AutoCAD 2021 MCP**! Cualquier aporte, sugerencia o revisión técnica es bienvenido.

## Cómo participar

- **Sugerencias y reportes de errores (Issues):** Abrí un Issue describiendo el problema o la propuesta de mejora. Si reportás un error, incluí:
  - Versión de Windows (10/11, 64-bit).
  - Versión e idioma de AutoCAD (por ejemplo, AutoCAD 2021 English).
  - Versión de Python (`python --version`).
  - Cliente MCP utilizado (Google Antigravity, OpenAI Codex, Claude Desktop, etc.).
  - Pasos para reproducir el problema y fragmento de log relevante (sin rutas privadas ni datos de clientes).

## Cómo enviar Pull Requests

1. Creá una rama nueva a partir de `main`.
2. Hacé cambios acotados y enfocados en un solo objetivo.
3. Si modificaste archivos incluidos en la especificación JSON empaquetada (`especificacion_del_agente_y_mcp_autocad_2021-V2.0.0.json`), ejecutá:
   ```powershell
   python pack_spec.py
   ```
4. Antes de abrir el PR, verificá que pasen las suites de prueba y auditoría:
   ```powershell
   python run_tests_v2.0.0.py
   python -m unittest discover -s tests -v
   python .agents/skills/cad-biblioteca-auditor/scripts/audit_biblioteca_skills.py --agent-root . --markdown
   ```
5. Abrí el Pull Request explicando qué cambia, por qué y cómo lo verificaste.

## Invariantes técnicas del proyecto

Para mantener la seguridad y estabilidad entre modo Headless y Live GUI:

- **Circuit Breaker:** Respetá las reglas de seguridad de `mcp-autocad/server.py` (no relajar el bloqueo de `startapp`, `_.SHELL`, `vl-file-*`, `eval`, `read`, `netload` ni escritura con `open`).
- **AutoLISP Headless:** No uses objetos ActiveX/COM de interfaz (`vla-*`, `vlax-get-acad-object`) en rutinas destinadas a `accoreconsole.exe`; usá AutoLISP estándar (`entget`, `entmake`, `entmod`, `ssget`, `tblnext`, `trans`).
- **Restauración de `FILEDIA`:** Todo script que establezca `FILEDIA 0` debe restaurar incondicionalmente `FILEDIA 1` antes de terminar o salir.
- **Coordenadas OCS → WCS:** Convertí los puntos `DXF 10` de `TEXT`, `INSERT` y `LWPOLYLINE` desde OCS a WCS con `(trans pt (if norm norm '(0 0 1)) 0)`. Recordá que `MTEXT` ya almacena `DXF 10` en WCS.
- **Comandos internacionales:** Usá siempre prefijos `_` y `-` para comandos en línea (por ejemplo, `_-LAYER`, `_-PLOT`, `_.AUDIT`, `_.QSAVE`).

## Privacidad y licencias

- **Sin datos privados:** No incluyas archivos `.dwg` de clientes, credenciales, tokens, rutas de red privadas (UNC como `\\servidor\carpeta`) ni nombres internos de estudios u organizaciones.
- **Compatibilidad de licencias:** Todo código nuevo debe ser compatible con la licencia [MIT](LICENSE) del repositorio. No agregues rutinas AutoLISP ni fragmentos de terceros sin atribución y licencia compatible.
