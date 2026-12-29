# Guía Detallada de Fases, Configuración y Verificación (`instalador`)

Material de referencia extendido para [SKILL.md](../SKILL.md). Consultar solo la sección correspondiente a la fase activa para mantener el contexto liviano.

---

## 1. Explicación Simple del Agente y sus Partes (Fase 0 — No Programadores)

Si el usuario no tiene perfil técnico o pide entender cómo funciona el agente antes de empezar, presentar este resumen en lenguaje cotidiano:

- **¿Cómo trabaja con AutoCAD?**  
  El agente abre y procesa archivos `.dwg` **en segundo plano** (sin necesidad de tener la ventana de AutoCAD abierta), por lo que suele responder en pocos segundos. Si se le pide trabajar sobre un plano ya abierto en pantalla o sobre la selección actual con el mouse, también puede conectarse a esa ventana. Antes de modificar cualquier plano, crea **automáticamente una copia de respaldo** (`<Nombre>-Legacy-0.dwg`, `-Legacy-1.dwg`, etc.) y, si algo falla, vuelve atrás sin dañar el archivo original.

- **¿Qué es cada parte del agente?**

| Parte | En palabras simples |
|---|---|
| **Servidor MCP (`mcp-autocad/`)** | Es el **puente seguro** que conecta a la IA con AutoCAD, validando que las órdenes sean seguras antes de ejecutarlas. |
| **Skills (`.agents/skills/`)** | Son **manuales especializados** por tarea (inspeccionar planos, revisar calidad, crear rutinas, instalar, auditar). El asistente solo abre el manual que necesita en cada momento. |
| **Memoria (`MEMORY.md`)** | Es la **libreta de normas generales** de la oficina o proyecto (capas transversales, formatos, criterios comunes). Nunca se modifica sin aprobación explícita. |
| **Constitución y Reglas (`AGENTS.md`, `.agents/rules/`)** | Son las **reglas de seguridad y trabajo** del asistente (hacer respaldos, verificar que el plano no quede dañado y no cambiar configuraciones riesgosas). |
| **Biblioteca AutoLISP (`lisp-library/` o carpeta compartida)** | Es la **caja de herramientas** con rutinas reutilizables para AutoCAD, separando las que usa la IA de las que usa el usuario manualmente. |
| **Curador de sesión (`session-curator`)** | Al terminar un trabajo aprobado, revisa si se aprendió alguna regla nueva útil y **propone** guardarla (el usuario decide si sí o si no). |
| **Auditor semanal (`cad-biblioteca-auditor`)** | Un control periódico (o a pedido) que revisa que las rutinas, manuales y la memoria sigan ordenados, sin errores ni duplicados. |
| **Sincronización Git** | Es un sistema de **respaldo y sincronización** para que, si se trabaja en más de una computadora (por ejemplo, oficina y casa), ambas tengan exactamente las mismas herramientas y criterios. |

---

## 2. Entorno Python, Dependencias y Clientes MCP (Fase 2)

### Dependencias Python (`requirements.txt`)
- Requiere Python **3.10+** disponible como `python` o `py` en `PATH`.
- Paquetes gestionados por los instaladores:
  - `mcp>=1.2.0,<2.0.0`
  - `pywin32>=306`
  - `pydantic>=2.0.0`
  - `openpyxl>=3.1.0`
  - `pypdfium2>=4.25.0`
  - `Pillow>=10.0.0`

### Detección de `accoreconsole.exe`
- Los instaladores buscan automáticamente en `C:\Program Files\Autodesk\AutoCAD <año>\` y `D:\Program Files\Autodesk\AutoCAD <año>\` (AutoCAD **2021–2026**, preferiblemente en inglés).
- Si está en otra ubicación, registrar la ruta exacta en `ACAD_CONSOLE_PATH`.

### Métodos de Instalación
- **Asistente visual (`instalar.bat` → `installer_gui.ps1`):** recomendado para configuración guiada con selector de carpetas y verificación de rutas.
- **Línea de comandos (`setup_local.bat`):** recomendado para despliegues rápidos o automatizados desde CMD/PowerShell.
- Respetar `ACAD_MCP_DEV_NO_INSTALL=1` en entornos temporales de prueba para evitar registrar rutas globales de forma accidental.

### Archivos de Configuración por Cliente MCP
| Cliente | Archivo(s) de configuración |
|---|---|
| **Google Antigravity** | `~/.gemini/config/mcp_config.json`, `~/.gemini/antigravity/mcp_config.json`, `~/.gemini/antigravity-ide/mcp_config.json` |
| **OpenAI Codex** | `~/.codex/config.toml` (sección `[mcp_servers.autocad_2021]`) |
| **Claude Desktop** | `%APPDATA%\Claude\claude_desktop_config.json` |

Variables de entorno configuradas en cada entrada MCP:
- `ACAD_CONSOLE_PATH` (ruta a `accoreconsole.exe`).
- `AGENTE_ROOT` (carpeta raíz donde se instaló el agente).
- `ACAD_EXTRA_LISP_DIRS` (opcional: carpetas externas verificadas separadas por `;`).

---

## 3. Ubicaciones de Confianza en AutoCAD (`Trusted Locations` / `TRUSTEDPATHS`) (Fase 3)

Recomendado para evitar advertencias repetitivas de seguridad al ejecutar `.lsp` en la ventana gráfica de AutoCAD (en segundo plano con `accoreconsole.exe` ya opera automáticamente):

1. En AutoCAD, ejecutar `OPTIONS` (o `OP`) y abrir la pestaña **Files** (*Archivos*).
2. Desplegar **Trusted Locations** (*Ubicaciones de confianza*), hacer clic en **Add...** (*Añadir...*) y luego en **Browse...** (*Examinar...*).
3. Seleccionar la carpeta destino agregando el sufijo **`\...`** al final (ejemplo: `<carpeta_destino>\...`) para autorizar también sus subcarpetas (`lisp-library`, `.agents\skills`, etc.). Repetir con la carpeta externa de `ACAD_EXTRA_LISP_DIRS` si existe.
4. Si aparece confirmación de seguridad, pulsar **Continue** (*Continuar*); luego **Apply** (*Aplicar*) y **OK** (*Aceptar*).

*Alternativa por comando:* agregar `;<carpeta_destino>\...` a la variable `TRUSTEDPATHS`, manteniendo `SECURELOAD = 1` como valor seguro recomendado en GUI.

---

## 4. Detalle de Sincronización Git Silenciosa (Fase 5)

La sincronización programada opcional en Windows reutiliza `scripts/register_scheduled_sync.ps1` + `scripts/run_sync_hidden.vbs` (lanzador oculto vía `wscript.exe //B //nologo`, sin ventana ni robo de foco).

### Opciones de Frecuencia
- **Cada 5 minutos:** valor predeterminado en `scripts/register_scheduled_sync.ps1` (tarea `AgenteAutoCAD_Sync_GitHub_5min`).
- **Cada 15 minutos / 1 hora:** ajustar el intervalo del trigger (`New-TimeSpan`) antes de registrar la tarea.
- **Manual:** no registrar tarea programada; sincronizar manualmente con `git pull --ff-only`.

### Comportamiento de `scripts/sync_from_github.ps1`
- Ejecuta `git fetch origin main`.
- Omite el `pull` si hay cambios locales rastreados sin confirmar (`git diff --stat`) para evitar colisiones.
- Aplica `git pull --ff-only origin main` (con respaldo `--rebase --autostash` si no es fast-forward).
- Registra actividad en `logs/github_sync.log` con rotación automática al superar `2 MB`.
- Si `ACAD_EXTRA_LISP_DIRS` apunta a un repositorio Git accesible, intenta sincronizarlo también usando `safe.directory=*`.

> Antes de registrar la tarea, revisar `scripts/sync_from_github.ps1` junto con el usuario para confirmar que únicamente apunte a su propio repositorio y a su `ACAD_EXTRA_LISP_DIRS` configurado.

---

## 5. Plantilla de Confirmación, Ejecución y Checklist Post-Instalación (Fase 8)

### 5.1 Tabla Resumen de Confirmación Previa

| Fase | Parámetro | Decisión Confirmada |
|---|---|---|
| 1 | Identidad / Disciplina / Perfil | *(resumen)* |
| 2 | Ruta / `accoreconsole.exe` / Método / Clientes MCP | *(resumen)* |
| 3 | Biblioteca AutoLISP / `ACAD_EXTRA_LISP_DIRS` | *(resumen)* |
| 4 | Skills base / Esqueletos / Enlaces globales | *(resumen)* |
| 5 | Remoto `origin` / Sync programada / Curaduría | *(resumen)* |
| 6 | Auditoría semanal / Entorno / Horario / Canal / Push bitácora / Revisión novedades base (semanal/mensual/no) | *(resumen)* |
| 7 | Semilla opcional de `MEMORY.md` | *(resumen)* |

Pedir **confirmación explícita** antes de aplicar cambios. Si el usuario corrige un parámetro, actualizar la tabla y volver a confirmar.

### 5.2 Secuencia de Ejecución con Respaldos
1. Respaldar archivos de configuración existentes antes de modificarlos (`mcp_config.json`, `config.toml`, `claude_desktop_config.json`, `MEMORY.md`).
2. Ejecutar el método elegido (`instalar.bat` / `installer_gui.ps1` o `setup_local.bat`) o aplicar las configuraciones equivalentes con `ACAD_CONSOLE_PATH`, `AGENTE_ROOT` y (si aplica) `ACAD_EXTRA_LISP_DIRS`.
3. Crear esqueletos de skills adicionales aprobados (si aplica) y actualizar únicamente el índice / semilla aprobada en `MEMORY.md`.
4. Registrar la tarea programada de sincronización Git y/o la programación de auditoría semanal únicamente si fueron confirmadas explícitamente.

### 5.3 Checklist Completo de Verificación Post-Instalación
1. **Suite de pruebas del agente:**
   ```powershell
   python run_tests_v2.0.0.py
   ```
   Verificar que todas las pruebas unitarias y de integración finalicen en éxito.
2. **Auditoría de biblioteca y skills:**
   ```powershell
   python .agents/skills/cad-biblioteca-auditor/scripts/audit_biblioteca_skills.py --markdown
   ```
   *(Con biblioteca externa, agregar `--lisp-root "<ruta>"`.)* Confirmar `0` hallazgos críticos y `0` desincronizaciones AST con `mcp-autocad/server.py`.
3. **Conectividad MCP de solo lectura:** tras reiniciar o recargar el cliente MCP, ejecutar `inspect_cad_headless` sobre un DWG de prueba (sin modificarlo) para confirmar comunicación con `accoreconsole.exe` y encapsulamiento seguro de datos.
4. **Higiene de perfil de AutoCAD:** confirmar que la ejecución headless restaura `FILEDIA 1` al finalizar para no deshabilitar cuadros de diálogo en la interfaz gráfica.
5. **Ubicaciones de confianza en AutoCAD (opcional recomendado):** confirmar si el usuario ya agregó `<carpeta_destino>\...` (y la carpeta externa de `ACAD_EXTRA_LISP_DIRS` si aplica) en **Trusted Locations** (`TRUSTEDPATHS`, `SECURELOAD = 1`).
