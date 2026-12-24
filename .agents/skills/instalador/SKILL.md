---
name: instalador
description: Asistente interactivo por fases para instalar y configurar una instancia del Agente AutoCAD MCP (entorno Python, accoreconsole, clientes MCP, biblioteca AutoLISP, skills modulares, sincronización Git y canal de curado/auditoría semanal). Úsala cuando el usuario pida instalar, configurar, migrar o reconfigurar el agente en una estación de trabajo.
---

# Instalador — Asistente Interactivo de Despliegue y Configuración

Esta skill guía paso a paso al agente para **instalar, personalizar y verificar** una instancia limpia del Agente AutoCAD MCP en Windows, sin asumir preferencias del usuario y sin sobrescribir configuraciones existentes sin respaldo y confirmación explícita.

## Principios del Asistente

1. **Sin suposiciones implícitas:** Pregunta siempre antes de decidir rutas, clientes MCP, frecuencia de sincronización, canal de auditoría semanal o estándares de `MEMORY.md`.
2. **Interacción clara:** Usa `ask_question` cuando haya opciones cerradas (selección única o múltiple) y preguntas breves agrupadas para datos abiertos (rutas, URLs, nombres, correos, horarios).
3. **Aislamiento de repositorio:** Cada instancia opera únicamente sobre su propio repositorio remoto (`origin`). Nunca vincules ni sincronices memoria, skills o rutinas hacia o desde repositorios de otros estudios o agentes externos.
4. **Respaldo antes de mutar:** Antes de modificar configuraciones existentes (`mcp_config.json`, `config.toml`, `claude_desktop_config.json`, `MEMORY.md` o tareas programadas), muestra el cambio propuesto y pide confirmación explícita.
5. **Reutilización de scripts reales:** Apóyate en los instaladores y utilidades ya presentes en el repositorio (`instalar.bat`, `installer_gui.ps1`, `setup_local.bat`, `scripts/register_scheduled_sync.ps1`, `scripts/sync_from_github.ps1`).

---

## Fase 0 — Nivel de Experiencia, Modo Llamada y Guía para No Programadores (Pregunta Inicial)

Antes de entrar en preguntas técnicas de rutas, Python o MCP, realiza siempre esta **pregunta inicial** (usando `ask_question` para que el usuario elija una opción):

1. **¿Cuál es tu nivel de experiencia con programación, terminales e inteligencia artificial?**
   - *Usuario CAD sin experiencia en programación/IA (quiero una explicación simple antes de configurar).*
   - *Nivel intermedio (uso herramientas digitales a diario, pero prefiero guía paso a paso sin tecnicismos).*
   - *Perfil técnico / desarrollador (ir directo a las preguntas de configuración).*

### Recomendación de Modo Llamada (Voz)

- Si el usuario elige **usuario CAD sin experiencia** o **nivel intermedio**, recomiéndale explícitamente que en ese caso **puede ser mucho más cómodo y rápido hacer la instalación mediante el modo llamada (voz)** en lugar de responder preguntas escritas.
- Explícale que en modo llamada el asistente conversará con él en lenguaje cotidiano, resolverá sus dudas al instante y traducirá sus respuestas a la configuración técnica correcta antes de modificar nada.
- Si prefiere seguir por escrito, continúa con lenguaje llano, una o pocas preguntas por vez y sin jerga innecesaria.

### Explicación Simple del Agente y sus Partes (para No Programadores)

Si el usuario no tiene perfil técnico o pide entender cómo funciona el agente antes de empezar, preséntale este resumen en lenguaje cotidiano:

- **¿Cómo trabaja con AutoCAD?**  
  El agente abre y procesa tus archivos `.dwg` **en segundo plano** (sin necesidad de tener la ventana de AutoCAD abierta), por lo que suele responder en pocos segundos. Si le pedís trabajar sobre un plano que ya tenés abierto en pantalla o sobre tu selección actual con el mouse, también puede conectarse a esa ventana. Antes de modificar cualquier plano, crea **automáticamente una copia de respaldo** (`<Nombre>-Legacy-0.dwg`, `-Legacy-1.dwg`, etc.) y, si algo falla, vuelve atrás sin arruinar el archivo original.

- **¿Qué es cada parte del agente?**

| Parte | En palabras simples |
|---|---|
| **Servidor MCP (`mcp-autocad/`)** | Es el **puente seguro** que conecta a la IA con AutoCAD, validando que las órdenes sean seguras antes de ejecutarlas. |
| **Skills (`.agents/skills/`)** | Son **manuales especializados** por tarea (inspeccionar planos, revisar calidad, crear rutinas, instalar, auditar). El asistente solo abre el manual que necesita en cada momento. |
| **Memoria (`MEMORY.md`)** | Es la **libreta de normas generales** de tu oficina o proyecto (capas transversales, formatos, criterios comunes). Nunca se modifica sin tu aprobación explícita. |
| **Constitución y Reglas (`AGENTS.md`, `.agents/rules/`)** | Son las **reglas de seguridad y trabajo** del asistente (por ejemplo, hacer respaldos, verificar que el plano no quede dañado y no cambiar configuraciones riesgosas). |
| **Biblioteca AutoLISP (`lisp-library/` o carpeta compartida)** | Es la **caja de herramientas** con rutinas reutilizables para AutoCAD, separando las que usa la IA de las que usás vos manualmente. |
| **Curador de sesión (`session-curator`)** | Al terminar un trabajo que aprobaste, revisa si se aprendió alguna regla nueva útil y **te propone** guardarla (vos decidís si sí o si no). |
| **Auditor semanal (`cad-biblioteca-auditor`)** | Un control periódico (o a pedido) que revisa que las rutinas, manuales y la memoria sigan ordenados, sin errores ni duplicados. |
| **Sincronización Git** | Es un sistema de **respaldo y sincronización** para que, si trabajás en más de una computadora (por ejemplo, oficina y casa), ambas tengan exactamente las mismas herramientas y criterios. |

---

## Fase 1 — Identidad y Disciplina

Recoge el contexto base de la instancia antes de configurar rutas o skills:

1. **Nombre de la instancia / agente:** Identificador descriptivo para la instalación (por ejemplo, `Agente-CAD-Estudio` o el nombre del equipo/área).
2. **Disciplina principal** (selección única o múltiple):
   - Arquitectura
   - Estructural
   - Civil / Infraestructura
   - MEP (Eléctrica, Sanitaria, HVAC)
   - Mecánica / Industrial
   - Multidisciplinar
3. **Perfil de uso:**
   - Estación única (una sola PC local)
   - Múltiples estaciones sincronizadas (por ejemplo, Oficina / Casa mediante repositorio Git propio)

---

## Fase 2 — Entorno Local, AutoCAD y Clientes MCP

Valida los prerrequisitos locales y confirma cómo ejecutar la instalación:

1. **Ruta de instalación del agente:**
   - Recomendada: ruta corta sin espacios en raíz (por ejemplo, `C:\AgenteAutoCAD` o la opción corta predeterminada que ofrece `installer_gui.ps1`).
   - Alternativa: carpeta dentro del perfil de usuario.
   - Ruta personalizada elegida por el usuario (advertir si contiene espacios, porque pueden complicar rutas en scripts o consola de AutoCAD).
2. **Versión y ruta de `accoreconsole.exe`:**
   - Confirmar versión instalada de **AutoCAD 2021–2026** (preferiblemente en inglés para máxima compatibilidad con comandos `_-`).
   - Los instaladores detectan automáticamente `accoreconsole.exe` en `C:\Program Files\Autodesk\AutoCAD <año>\` y `D:\Program Files\Autodesk\AutoCAD <año>\`; si la ruta es distinta, solicitar la ruta exacta para `ACAD_CONSOLE_PATH`.
3. **Entorno Python 3.10+ / `.venv` y método de instalación:**
   - Verificar que `python` o `py` (3.10 o superior) esté disponible en el `PATH`.
   - Dependencias gestionadas desde `requirements.txt`: `mcp>=1.2.0,<2.0.0`, `pywin32>=306`, `pydantic>=2.0.0`, `openpyxl>=3.1.0`, `pypdfium2>=4.25.0`, `Pillow>=10.0.0`.
   - Método preferido:
     - **Asistente visual (`instalar.bat` → `installer_gui.ps1`):** recomendado para configuración guiada con selector de carpetas y verificación de rutas.
     - **Línea de comandos (`setup_local.bat`):** recomendado para despliegues rápidos o automatizados desde CMD/PowerShell.
   - Confirmar si se debe respetar `ACAD_MCP_DEV_NO_INSTALL=1` en caso de estar trabajando en un entorno temporal de pruebas para evitar registrar rutas globales de forma accidental.
4. **Clientes MCP a registrar** (selección múltiple):
   - **Google Antigravity:** `~/.gemini/config/mcp_config.json`, `~/.gemini/antigravity/mcp_config.json` y `~/.gemini/antigravity-ide/mcp_config.json`.
   - **OpenAI Codex:** `~/.codex/config.toml` (sección `[mcp_servers.autocad_2021]`).
   - **Claude Desktop:** `%APPDATA%\Claude\claude_desktop_config.json`.
   - Variables configuradas en cada entrada MCP: `ACAD_CONSOLE_PATH`, `AGENTE_ROOT` y, si corresponde, `ACAD_EXTRA_LISP_DIRS`.

---

## Fase 3 — Arquitectura de Biblioteca AutoLISP

Define dónde vivirán las rutinas reutilizables y cómo se separarán de los módulos núcleo:

1. **Modalidad de biblioteca:**
   - **Integrada en `lisp-library/`** dentro del mismo repositorio del agente (ideal para estación única o despliegue simple).
   - **Externa compartida vía `ACAD_EXTRA_LISP_DIRS`** (carpeta local, ruta de red/UNC o repositorio Git independiente). Si se elige esta opción, solicitar la(s) ruta(s) exacta(s) y verificar accesibilidad de lectura.
2. **Estructura modular recomendada:**
   - `Agente/` — rutinas maestras headless, puras en AutoLISP (`entget`, `entmake`, `trans`, sin ActiveX GUI), invocables de forma segura por el agente.
   - `Usuario_directo/` — rutinas interactivas orientadas al usuario en AutoCAD GUI.
   - `LISP LISTA DE COMANDOS.txt` — catálogo unificado (Índice Rápido y Guía Detallada) mantenido actualizado junto con `Usuario_directo/`.
3. **Invariante de módulos núcleo:**
   - Aclarar siempre que `primitives.lsp` y `audit_topology.lsp` **permanecen permanentemente en `lisp-library/` local** dentro del repositorio del agente y nunca son reemplazados ni sombreados por directorios externos declarados en `ACAD_EXTRA_LISP_DIRS`.
4. **Ubicaciones de confianza en AutoCAD (`Trusted Locations` / `TRUSTEDPATHS`) — Recomendado:**
   - Recomendar al usuario autorizar en AutoCAD cualquier `.lsp` dentro de la carpeta destino instalada (y de la carpeta externa de `ACAD_EXTRA_LISP_DIRS`, si la usa) para evitar advertencias repetitivas de seguridad al trabajar en ventana abierta (el modo en segundo plano con `accoreconsole.exe` ya opera automáticamente):
     1. En AutoCAD, ejecutar `OPTIONS` (o `OP`) y abrir la pestaña **Files** (*Archivos*).
     2. Desplegar **Trusted Locations** (*Ubicaciones de confianza*), hacer clic en **Add...** (*Añadir...*) y luego en **Browse...** (*Examinar...*).
     3. Seleccionar la carpeta destino agregando el sufijo **`\...`** al final (ejemplo: `<carpeta_destino>\...`) para autorizar también sus subcarpetas (`lisp-library`, `.agents\skills`, etc.). Repetir con la carpeta externa de `ACAD_EXTRA_LISP_DIRS` si existe.
     4. Si aparece confirmación de seguridad, pulsar **Continue** (*Continuar*); luego **Apply** (*Aplicar*) y **OK** (*Aceptar*).
   - *Alternativa por comando:* agregar `;<carpeta_destino>\...` a la variable `TRUSTEDPATHS`, manteniendo `SECURELOAD = 1` como valor seguro recomendado en GUI.

---

## Fase 4 — Selección e Instalación de Skills

Configura las capacidades modulares que el agente cargará bajo demanda:

1. **Skills base disponibles** (confirmar cuáles habilitar):
   - `cad-inspector-base` — inspección headless de capas, textos, bloques dinámicos, atributos, límites espaciales y cubicaciones.
   - `cad-reviewer` — protocolo obligatorio de control de calidad (QA integrado) previo a reportar cualquier mutación.
   - `session-curator` — curaduría reactiva de fin de sesión para proponer aprendizajes globales en `MEMORY.md`.
   - `autolisp-developer` — desarrollo, depuración y empaquetado de rutinas AutoLISP seguras.
   - `cad-biblioteca-auditor` — auditoría periódica o a demanda de rutinas AutoLISP, catálogo, skills y `MEMORY.md`.
   - *(Esta misma skill `instalador` permanece disponible para futuras migraciones o altas de estaciones.)*
2. **Esqueletos opcionales de skills por tipo de plano / disciplina:**
   - Preguntar si el usuario desea crear esqueletos vacíos en `.agents/skills/<nombre-skill>/SKILL.md` para sus planos más frecuentes según la disciplina elegida en la Fase 1 (por ejemplo, plantas de distribución, detalles constructivos, esquemas unifilares, cómputos, etc.).
   - Recordar el **Principio de Especialización por Tipo de Plano**: todo estándar, regla gráfica o criterio particular de un tipo de plano vive exclusivamente en su Skill modular, nunca en `MEMORY.md`.
3. **Vinculación global de skills:**
   - Confirmar si se crean enlaces de unión de directorio (`mklink /J`, con respaldo por copia si no está permitido) hacia:
     - `~/.gemini/config/skills` (Google Antigravity)
     - `~/.codex/skills` (OpenAI Codex)

---

## Fase 5 — Sincronización Git y Curaduría de Sesión (`session-curator`)

Define cómo se mantiene actualizada la instancia entre estaciones y cómo evoluciona su memoria:

1. **Repositorio remoto propio (`origin`):**
   - Solicitar la URL del repositorio Git propio del usuario o equipo (o confirmar uso exclusivamente local sin remoto).
   - **Regla estricta:** no vincular ni hacer `push`/`pull` hacia repositorios de terceros o de otros estudios.
2. **Sincronización silenciosa programada en Windows:**
   - Preguntar si se desea activar la tarea programada silenciosa usando `scripts/register_scheduled_sync.ps1` + `scripts/run_sync_hidden.vbs` (ejecución oculta con `wscript.exe //B //nologo`, sin ventana ni robo de foco).
   - Frecuencia deseada:
     - **Cada 5 minutos** (valor actual predeterminado en `scripts/register_scheduled_sync.ps1`, tarea `AgenteAutoCAD_Sync_GitHub_5min`).
     - **Cada 15 minutos** (ajustar el intervalo del trigger antes de registrar la tarea).
     - **Manual** (no registrar tarea programada; sincronizar manualmente con `git pull --ff-only`).
   - Explicar que `scripts/sync_from_github.ps1` ejecuta `git fetch origin main`, aplica `git pull --ff-only` (con respaldo `--rebase --autostash`), omite el `pull` si hay cambios locales rastreados sin confirmar (`git diff --stat`), registra logs en `logs/github_sync.log` (rotación a 2 MB) y, si `ACAD_EXTRA_LISP_DIRS` apunta a un repositorio Git accesible, también intenta sincronizarlo con `safe.directory=*`.
   - Antes de registrar la tarea, revisar `scripts/sync_from_github.ps1` junto con el usuario para asegurar que únicamente apunte a su propio repositorio y a su `ACAD_EXTRA_LISP_DIRS` configurado (sin rutas de red heredadas ajenas).
3. **Flujo de curaduría de sesión (`session-curator`):**
   - Confirmar que el usuario acepta la regla de **aprobación humana explícita**: `session-curator` solo presenta un análisis estructurado al finalizar tareas validadas y **nunca** guarda ni modifica `MEMORY.md` sin confirmación explícita del usuario.

---

## Fase 6 — Medio y Esquema de Curado / Auditoría Semanal (`cad-biblioteca-auditor`)

Define cómo se audita de forma continua la salud de la biblioteca AutoLISP, las skills y `MEMORY.md`:

1. **Modalidad de activación:**
   - **Periódica automática** (recomendada para equipos activos o múltiples estaciones).
   - **Solo a demanda** (el usuario ejecuta la auditoría cuando lo considere necesario).
2. **Entorno de ejecución** (si es periódica):
   - **Local (`This Computer`):** mediante `/schedule` en el IDE o Tarea Programada de Windows. Permite inspeccionar el repositorio local y validar dependencias locales.
   - **Remoto / Nube:** ejecución en modo solo lectura sobre el repositorio; cualquier corrección o prueba que requiera AutoCAD se resuelve posteriormente en local.
3. **Día, hora y zona horaria:**
   - Solicitar explícitamente día de la semana, hora y zona horaria deseados (no fijar un horario por defecto sin confirmación).
4. **Medio de notificación y entrega** (selección múltiple):
   - Solo chat + artifact Markdown local en la sesión.
   - Registro persistente en bitácora `.agents/audits/weekly-audit-log.md`.
   - Correo electrónico (Gmail): especificar si se prefiere **envío directo** o **borrador**, y la dirección destinataria.
   - Webhook / Slack / GitHub Issue (solicitar endpoint o repositorio destino y aclarar si requiere configuración externa de credenciales).
   - **Política ante 0 hallazgos:** ¿mantener silencio o enviar un resumen breve confirmando que la corrida terminó limpia?
5. **Permiso para actualización automática de bitácora:**
   - Preguntar explícitamente si se autoriza (o no) el `commit`/`push` quirúrgico automático **exclusivamente** del archivo `.agents/audits/weekly-audit-log.md` tras cada auditoría programada (verificando previamente con `git diff --cached --name-only` que no haya ningún otro archivo en staging).
   - Aclarar que modificar, confirmar o enviar por Git rutinas LISP, skills, reglas o `MEMORY.md` sin aprobación explícita del usuario **sigue terminantemente prohibido**.
6. **Revisión periódica opcional de actualizaciones del agente base / crudo (el usuario puede rechazarla):**
   - Presentar como una **recomendación opcional (opt-in)** que el usuario puede aceptar o no libremente: programar una rutina periódica de **solo lectura** para revisar si hubo mejoras, correcciones o nuevas capacidades en el agente base (crudo) y evaluar si conviene incorporarlas a su instancia.
   - Opciones de frecuencia (preguntar con `ask_question`):
     - **1 vez por semana** (recomendado si quiere mantenerse al día con mejoras del núcleo MCP/skills).
     - **1 vez al mes** (ritmo más tranquilo para revisar novedades acumuladas).
     - **No activar / rechazar** (revisión únicamente manual si el usuario lo solicita).
   - **Condiciones estrictas si se acepta:**
     - Opera **únicamente en modo solo lectura**: solo entrega un resumen de cambios y recomendaciones sobre qué conviene portar; **nunca** aplica cambios ni sobrescribe personalizaciones locales sin aprobación explícita.
     - **Desacoplamiento estricto:** nunca sube, sincroniza ni exporta `MEMORY.md`, skills locales ni rutinas propias hacia el repositorio del agente base.
     - Confirmar el medio de entrega (el mismo canal elegido en el punto 4 o solo chat + artifact local).

---

## Fase 7 — Semilla Opcional de Estándares en `MEMORY.md`

Recoge únicamente estándares globales transversales (nunca reglas particulares de un tipo de plano, ni listas de comandos):

1. **Unidades por defecto:** valores preferidos de `INSUNITS` y `MEASUREMENT` (métrico vs. imperial).
2. **Capas transversales de revisión no imprimibles (opcional):** preguntar si desean declarar una capa global para notas/marcas de revisión no imprimibles (nombre, color ACI, espesor y bandera `plot = no`).
3. **Política de cómputos métricos:** confirmar si se exige entregar siempre una planilla Excel (`.xlsx`) editable con fórmulas vivas junto con cada cubicación o resumen de cantidades para auditoría humana.
4. **Política de verificación visual vectorial:** confirmar si toda mutación compleja (tablas, esquemas, anotaciones densas) debe incluir vista previa PDF/PNG vectorial (`capture_drawing_preview` / `_.-PLOT`) antes de darse por finalizada.
5. **Respeto a ajustes manuales en `MTEXT`:** confirmar la convención transversal de preservar el ancho manual de recuadro (`DXF 41`) en entidades `MTEXT` existentes, salvo pedido explícito del usuario.

> Recuerda mantener `MEMORY.md` por debajo del límite de **20 KB** y reservarlo exclusivamente para estándares globales y el índice de 1 línea de las skills aprobadas.

---

## Fase 8 — Resumen, Confirmación y Verificación Post-Instalación

### 8.1 Resumen y Confirmación Previa

Antes de ejecutar cualquier cambio en disco, tarea programada o configuración MCP, presenta una tabla resumen con todas las respuestas recogidas en las Fases 1–7:

| Fase | Parámetro | Decisión Confirmada |
|---|---|---|
| 1 | Identidad / Disciplina / Perfil | *(resumen)* |
| 2 | Ruta / `accoreconsole.exe` / Método / Clientes MCP | *(resumen)* |
| 3 | Biblioteca AutoLISP / `ACAD_EXTRA_LISP_DIRS` | *(resumen)* |
| 4 | Skills base / Esqueletos / Enlaces globales | *(resumen)* |
| 5 | Remoto `origin` / Sync programada / Curaduría | *(resumen)* |
| 6 | Auditoría semanal / Entorno / Horario / Canal / Push bitácora / Revisión novedades base (semanal/mensual/no) | *(resumen)* |
| 7 | Semilla opcional de `MEMORY.md` | *(resumen)* |

Pide **confirmación explícita** antes de aplicar cambios. Si el usuario corrige un parámetro, actualiza la tabla y vuelve a confirmar.

### 8.2 Ejecución de la Instalación

Una vez confirmada la tabla:

1. Respaldar archivos de configuración existentes antes de modificarlos (`mcp_config.json`, `config.toml`, `claude_desktop_config.json`, `MEMORY.md`).
2. Ejecutar el método elegido (`instalar.bat` / `installer_gui.ps1` o `setup_local.bat`) o aplicar manualmente las configuraciones equivalentes con las variables confirmadas (`ACAD_CONSOLE_PATH`, `AGENTE_ROOT`, y opcionalmente `ACAD_EXTRA_LISP_DIRS`).
3. Crear esqueletos de skills adicionales aprobados (si aplica) y actualizar únicamente el índice / semilla aprobada en `MEMORY.md`.
4. Registrar la tarea programada de sincronización Git y/o la programación de auditoría semanal únicamente si fueron confirmadas explícitamente.

### 8.3 Checklist de Verificación Post-Instalación

Ejecuta y reporta el resultado de estas comprobaciones al finalizar:

1. **Suite de pruebas del agente:**
   ```powershell
   python run_tests_v2.0.0.py
   ```
   Verificar que todas las pruebas unitarias y de integración finalicen en éxito.
2. **Auditoría de biblioteca y skills:**
   ```powershell
   python .agents/skills/cad-biblioteca-auditor/scripts/audit_biblioteca_skills.py --markdown
   ```
   *(Si se configuró biblioteca externa, pasar `--lisp-root "<ruta>"`.)* Verificar que no existan hallazgos críticos ni desincronizaciones con `mcp-autocad/server.py`.
3. **Conectividad MCP de solo lectura:**
   - Tras reiniciar o recargar el cliente MCP, ejecutar una inspección de solo lectura con `inspect_cad_headless` sobre un DWG de prueba (sin modificarlo) para confirmar comunicación con `accoreconsole.exe` y encapsulamiento correcto de datos.
4. **Higiene de perfil de AutoCAD:**
   - Confirmar que la ejecución headless restaura `FILEDIA 1` al finalizar para no deshabilitar los cuadros de diálogo en la interfaz gráfica de AutoCAD.
5. **Ubicaciones de confianza en AutoCAD (opcional pero recomendado):**
   - Confirmar con el usuario si ya agregó `<carpeta_destino>\...` (y, si aplica, la carpeta externa de `ACAD_EXTRA_LISP_DIRS` terminada en `\...`) en **Trusted Locations** (`TRUSTEDPATHS`, manteniendo `SECURELOAD = 1`).

---

## Reglas de Seguridad y Límites

- **Nunca sobrescribas** archivos de configuración preexistentes de clientes MCP, tareas programadas ni `MEMORY.md` sin respaldo previo y confirmación explícita del usuario.
- **Nunca vincules ni sincronices** la instancia con repositorios remotos ajenos o de otros estudios; verifica siempre que `origin` pertenezca al usuario o su equipo.
- **Nunca ejecutes** `accoreconsole.exe` mediante shell crudo (`run_command`/PowerShell) para inspeccionar o modificar planos; usa exclusivamente las herramientas MCP headless.
- **Nunca desactives** el Circuit Breaker ni las validaciones de rutas permitidas (`ACAD_EXTRA_LISP_DIRS` solo debe contener carpetas verificadas y confiables).
- **Respeto estricto a `MEMORY.md`:** no almacenes credenciales, tokens, rutas personales innecesarias, sintaxis de comandos ni reglas específicas de un tipo de plano en la memoria global.
