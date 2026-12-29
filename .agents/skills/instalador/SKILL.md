---
name: instalador
description: Asistente interactivo por fases para instalar y configurar una instancia del Agente AutoCAD MCP (entorno Python, accoreconsole, clientes MCP, biblioteca AutoLISP, skills modulares, sincronización Git y canal de curado/auditoría semanal). Úsala cuando el usuario pida instalar, configurar, migrar o reconfigurar el agente en una estación de trabajo.
---

# Instalador — Asistente Interactivo de Despliegue y Configuración

Guía paso a paso para **instalar, personalizar y verificar** una instancia limpia del Agente AutoCAD MCP en Windows sin asumir preferencias ni sobrescribir configuraciones sin respaldo y confirmación explícita.

> **Referencia detallada:** consultar [references/guia-fases-y-verificacion.md](references/guia-fases-y-verificacion.md) solo para la fase activa (tabla para no programadores, rutas MCP, `TRUSTEDPATHS`, detalle de sync Git y checklist completo).

## Principios del Asistente

1. **Sin suposiciones implícitas:** pregunta siempre antes de decidir rutas, clientes MCP, frecuencia de sincronización, canal de auditoría semanal o estándares de `MEMORY.md`.
2. **Interacción clara:** usa `ask_question` para opciones cerradas y preguntas breves agrupadas para datos abiertos (rutas, URLs, correos, horarios).
3. **Aislamiento de repositorio:** cada instancia opera únicamente sobre su propio `origin`. Nunca vincules ni sincronices memoria, skills o rutinas con repositorios externos o de otros estudios.
4. **Respaldo antes de mutar:** antes de modificar `mcp_config.json`, `config.toml`, `claude_desktop_config.json`, `MEMORY.md` o tareas programadas, muestra el cambio propuesto y pide confirmación explícita.
5. **Reutilización de scripts reales:** apóyate en `instalar.bat`, `installer_gui.ps1`, `setup_local.bat`, `scripts/register_scheduled_sync.ps1` y `scripts/sync_from_github.ps1`.

---

## Fase 0 — Nivel de Experiencia y Modo Llamada

Antes de preguntas técnicas, consulta con `ask_question`:
1. **Nivel de experiencia con programación, terminales e IA:**
   - *Usuario CAD sin experiencia (explicación simple primero).*
   - *Nivel intermedio (guía paso a paso sin tecnicismos).*
   - *Perfil técnico / desarrollador (ir directo a configuración).*
2. Si elige **sin experiencia** o **intermedio**, recomienda explícitamente el **modo llamada (voz)** por ser más cómodo y rápido que responder por escrito; si prefiere texto, usa lenguaje llano.
3. Si pide entender cómo funciona el agente antes de empezar, muestra el resumen y tabla de componentes de la Sección 1 de [references/guia-fases-y-verificacion.md](references/guia-fases-y-verificacion.md).

## Fase 1 — Identidad y Disciplina

Recoge: **nombre de la instancia**, **disciplina principal** (Arquitectura, Estructural, Civil, MEP, Mecánica/Industrial o Multidisciplinar) y **perfil de uso** (estación única o múltiples estaciones sincronizadas vía Git propio).

## Fase 2 — Entorno Local, AutoCAD y Clientes MCP

Confirma:
1. **Ruta destino:** recomendada corta sin espacios en raíz (p. ej., `C:\AgenteAutoCAD`); advertir si tiene espacios.
2. **AutoCAD / `accoreconsole.exe`:** versión **2021–2026** (preferible en inglés); autodetección en `Program Files\Autodesk\AutoCAD <año>\` o ruta exacta para `ACAD_CONSOLE_PATH`.
3. **Python 3.10+ y método:** `instalar.bat` (`installer_gui.ps1`, visual guiado) o `setup_local.bat` (CLI). Respetar `ACAD_MCP_DEV_NO_INSTALL=1` en pruebas.
4. **Clientes MCP a registrar:** Google Antigravity, OpenAI Codex y/o Claude Desktop. Rutas exactas de archivos y dependencias en la Sección 2 de [references/guia-fases-y-verificacion.md](references/guia-fases-y-verificacion.md).

## Fase 3 — Arquitectura de Biblioteca AutoLISP

1. **Modalidad:** integrada en `lisp-library/` (default) o externa compartida vía `ACAD_EXTRA_LISP_DIRS` (verificar lectura).
2. **Estructura sugerida:** `Agente/` (headless puro, sin ActiveX GUI), `Usuario_directo/` (GUI interactiva) y `LISP LISTA DE COMANDOS.txt`.
3. **Invariante de módulos núcleo:** `primitives.lsp` y `audit_topology.lsp` permanecen siempre en `lisp-library/` local y nunca son reemplazados ni sombreados por `ACAD_EXTRA_LISP_DIRS`.
4. **Trusted Locations (`TRUSTEDPATHS`):** recomendar autorizar `<carpeta_destino>\...` (y la carpeta externa si aplica) manteniendo `SECURELOAD = 1` según la Sección 3 de [references/guia-fases-y-verificacion.md](references/guia-fases-y-verificacion.md).

## Fase 4 — Selección e Instalación de Skills

1. **Skills base:** `cad-inspector-base`, `cad-reviewer`, `session-curator`, `autolisp-developer`, `cad-biblioteca-auditor` (y esta misma skill `instalador`).
2. **Esqueletos opcionales:** consultar si desea crear esqueletos en `.agents/skills/<nombre>/SKILL.md` por tipo de plano según la Fase 1 (Principio de Especialización: reglas particulares viven en su Skill, nunca en `MEMORY.md`).
3. **Vinculación global:** confirmar creación de junctions (`mklink /J`, con respaldo por copia limpia) en `~/.gemini/config/skills` (Antigravity) y `~/.codex/skills` (Codex).

## Fase 5 — Sincronización Git y Curaduría de Sesión

1. **Remoto propio (`origin`):** solicitar URL del repositorio del usuario/equipo (o uso solo local). Prohibido vincular repositorios ajenos.
2. **Tarea programada silenciosa:** consultar si desea activar `scripts/register_scheduled_sync.ps1` + `scripts/run_sync_hidden.vbs` (5 min, 15 min, 1 h o manual). Revisar comportamiento y rutas de `scripts/sync_from_github.ps1` según la Sección 4 de [references/guia-fases-y-verificacion.md](references/guia-fases-y-verificacion.md).
3. **Curaduría (`session-curator`):** confirmar la regla de **aprobación humana explícita** antes de guardar cualquier cambio en `MEMORY.md`.

## Fase 6 — Auditoría Semanal (`cad-biblioteca-auditor`)

1. **Activación:** periódica automática o solo a demanda.
2. **Entorno** (si es periódica): **Local (`This Computer`)** vía `/schedule` o Tarea Programada, o **Remoto / Nube** (solo lectura).
3. **Día, hora y zona horaria:** pedir siempre explícitamente (no fijar por defecto).
4. **Canal de entrega** (selección múltiple): chat + artifact local, `.agents/audits/weekly-audit-log.md`, correo (borrador o envío directo), Webhook/Slack/Issue, y política ante `0` hallazgos.
5. **Commit automático de bitácora:** preguntar si autoriza `commit`/`push` quirúrgico **exclusivamente** de `.agents/audits/weekly-audit-log.md` (verificado con `git diff --cached --name-only`). Modificar/subir LISP, skills, reglas o `MEMORY.md` sin aprobación sigue prohibido.
6. **Revisión periódica opcional de actualizaciones del agente base / crudo (opt-in):** preguntar con `ask_question` (*1 vez por semana*, *1 vez al mes* o *No activar*). Si se acepta: opera **solo en lectura** (resumen y recomendaciones, nunca aplica cambios sin aprobación), mantiene **desacoplamiento estricto** (nunca exporta memoria, skills ni rutinas propias al repo base) y usa el canal confirmado.

## Fase 7 — Semilla Opcional en `MEMORY.md`

Solo estándares globales transversales (< **20 KB**, sin listas de comandos ni reglas de un plano específico):
1. Unidades por defecto (`INSUNITS` y `MEASUREMENT`).
2. Capa global de revisión no imprimible (opcional: nombre, color ACI, espesor, `plot = no`).
3. Exigir planilla Excel (`.xlsx`) editable con fórmulas vivas en cómputos métricos.
4. Verificación visual vectorial (`capture_drawing_preview` / `_.-PLOT`) en mutaciones complejas.
5. Respeto a anchos manuales `DXF 41` en `MTEXT` existentes.

## Fase 8 — Resumen, Confirmación y Verificación

1. **Tabla resumen y confirmación:** presentar todas las decisiones de las Fases 1–7 usando la plantilla de la Sección 5.1 de [references/guia-fases-y-verificacion.md](references/guia-fases-y-verificacion.md) y esperar confirmación explícita.
2. **Ejecución:** respaldar configs existentes, ejecutar el instalador/configuración aprobada, crear esqueletos opcionales, sembrar `MEMORY.md` y registrar tareas programadas confirmadas (Sección 5.2 de la referencia).
3. **Verificación obligatoria:** ejecutar y reportar:
   ```powershell
   python run_tests_v2.0.0.py
   python .agents/skills/cad-biblioteca-auditor/scripts/audit_biblioteca_skills.py --markdown
   ```
   Más prueba de solo lectura con `inspect_cad_headless`, restauración de `FILEDIA 1` y estado de `TRUSTEDPATHS` (Sección 5.3 de la referencia).

## Reglas de Seguridad y Límites

- **Nunca sobrescribas** configs MCP, tareas programadas ni `MEMORY.md` sin respaldo y confirmación explícita.
- **Nunca vincules ni sincronices** con repositorios ajenos o de otros estudios; verifica siempre que `origin` pertenezca al usuario.
- **Nunca ejecutes** `accoreconsole.exe` por shell crudo (`run_command`/PowerShell); usa solo herramientas MCP headless.
- **Nunca desactives** el Circuit Breaker ni la validación de `ACAD_EXTRA_LISP_DIRS`.
- **Higiene de `MEMORY.md`:** sin credenciales, tokens, rutas personales innecesarias, comandos ni reglas particulares de un tipo de plano.
