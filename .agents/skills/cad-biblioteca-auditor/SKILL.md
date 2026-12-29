---
name: cad-biblioteca-auditor
description: Auditoría determinística periódica o bajo demanda de rutinas AutoLISP, catálogo de comandos, Skills modulares y MEMORY.md (solo lectura salvo bitácora opcional).
---

# CAD Biblioteca & Skills Auditor

Ejecuta una revisión técnica determinística sobre la biblioteca AutoLISP, el catálogo de comandos, las Skills modulares en `.agents/skills/`, las reglas y `MEMORY.md`.

## 1. Regla de Solo Lectura
- **Prohibido modificar, confirmar (`git commit`) o enviar (`git push`)** rutinas `.lsp`, Skills, reglas, `AGENTS.md` o `MEMORY.md` sin aprobación explícita del usuario.
- **Excepción quirúrgica opcional:** cuando el flujo programado esté habilitado, solo puede actualizarse y versionarse `.agents/audits/weekly-audit-log.md` (verificando previamente que el diff en staging contenga únicamente ese archivo).

## 2. Ejecución del Validador Determinístico
El script usa únicamente biblioteca estándar de Python (sin `win32com` ni `fastmcp`) y funciona tanto en modo monorepositorio (`lisp-library/`) como con biblioteca externa (`--lisp-root` o `ACAD_EXTRA_LISP_DIRS`):

```bash
python .agents/skills/cad-biblioteca-auditor/scripts/audit_biblioteca_skills.py --days 7 --json
```

Opciones principales:
- `--json` / `--markdown`: formato de salida estructurado o en tabla.
- `--days N`: ventana de historial Git a inspeccionar (por defecto `7`).
- `--agent-root <ruta>`: raíz del repositorio del agente (por defecto 4 niveles arriba del script).
- `--lisp-root <ruta>`: raíz de la biblioteca AutoLISP (por defecto el primer directorio válido de `ACAD_EXTRA_LISP_DIRS`, o `<agent-root>/lisp-library`).

## 3. Suites de Validación
- **Suite A — Sincronización AST:** compara por `ast.parse` las constantes del Circuit Breaker del script frente a `mcp-autocad/server.py` (incluyendo `_MCP_CORE_MODULES`), detectando cualquier *drift*.
- **Suite B — AutoLISP Headless Estricto:** valida balance de paréntesis/cadenas/comentarios, Circuit Breaker, prohibición de ActiveX GUI, `(vl-load-com)`, no sobrescritura global de `*error*`, restauración de `FILEDIA 1` y guardia de Espacio Modelo en `entmake`.
- **Suite C — AutoLISP GUI (`Usuario_directo/`):** permite ActiveX y escritura de archivos en rutinas interactivas, manteniendo chequeos de sintaxis, restauración de `FILEDIA 1` y manejo de `*error*`. En rutinas duales referenciadas por Skills para carga headless aplica también reglas estrictas.
- **Suite D — Trazabilidad y Duplicados:** verifica correspondencia entre rutinas `Agente/`, `Usuario_directo/`, `LISP LISTA DE COMANDOS.txt` (Partes 1 y 2), referencias en `SKILL.md` y clústeres de helpers duplicados.
- **Suite E — Higiene de Repositorio:** controla el límite de `20 KB` de `MEMORY.md`, frontmatter YAML y tamaños de `SKILL.md`, duplicados SHA-256 entre núcleo MCP y biblioteca, enlaces en `AGENTS.md`, estructura de `curator-memory.md`, estado de `README.md` y metadatos Git.

## 4. Flujo Básico de Trabajo
1. Ejecutar el validador determinístico con `--json` o `--markdown`.
2. Revisar los hallazgos priorizados (`CRITICO`, `MEDIO`, `MEJORA`), verificando `circuit_breaker_sync.drift_count` y `counts.CRITICO`.
3. *(Recomendado ante hallazgos `CRITICO`/`MEDIO` o cambios de arquitectura)* Invocar en **modo solo lectura** el subagente cuestionador definido en `.agents/subagents/audit-challenger.md` para obtener una segunda opinión sobre falsos positivos, puntos ciegos y riesgo de regresiones.
4. Si el registro en bitácora está habilitado, actualizar `.agents/audits/weekly-audit-log.md` con nuevos IDs (`AUD-YYYY-NNN`), cambios de estado y métricas de salud.
5. Presentar el resumen (incluyendo el veredicto del cuestionador si se ejecutó) al usuario y **esperar aprobación explícita** antes de aplicar cualquier corrección en código, Skills o memoria.

## 5. Configuración de Cadencia y Canales
La frecuencia de ejecución programada, el modo de ejecución (local o remoto) y el canal de notificación/curaduría periódica (chat, bitácora local, correo/Gmail, webhook, etc.) **no están fijados en esta Skill**: se configuran según las preferencias de cada entorno mediante la skill `instalador`.
