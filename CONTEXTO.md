# Planos — contexto completo del proyecto

Documento de referencia para humanos y agentes. Actualizado al estado del código en `main`.

## Qué es

App **local** (solo esta computadora) para convertir croquis de **sitios de telecomunicaciones** en planos de **planta** y **elevación**.

Dominio típico: predio, torre (triangular / monopolo / arriostrada), equipos en suelo (CWP, paredilla, cuarto eléctrico, etc.), puerta/portón, y equipos en torre (MW, RF sectores, soportes vacíos) con altura y pata.

No es un generador de planos habitacionales. No abre ni modifica `TORRES.dwg`.

## Arranque

```bat
Abrir Planos.bat
```

O:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python.exe app\server.py
```

- URL: `http://127.0.0.1:8766`
- Entorno oficial: **`.venv` del repo** (ya no `acad-mcp\.venv`)
- Dependencias: `pymupdf`, `ezdxf`, `pillow` (`requirements.txt`)

## Estructura del repo

| Ruta | Rol |
|------|-----|
| `Abrir Planos.bat` | Arranca el servidor con `.venv` |
| `app/server.py` | HTTP local + API JSON |
| `app/index.html` | UI: dashboard, formulario, ubicar, exportar |
| `app/lectura.py` | Sesión, dudas/formulario, tipos de torre |
| `app/exportar.py` | Piezas, planta/elevación, PDF+DXF, `sitios/` |
| `generador/dibujar.py` | Motor `Trazo` → PDF / DXF |
| `generador/resolver.py` | **Prototipo** reglas de cotas (CLI) |
| `generador/generar_1036.py` | **Prototipo** batch PA-CH-1036 |
| `sitios/<clave>/` | Sitios guardados; viajan en el repositorio |
| `app/sesiones/` | Sesiones de trabajo (gitignored) |
| `AGENTS.md` | Resumen corto para agentes |
| `CONTEXTO.md` | Este documento |

Paths relativos al repo (`Path(__file__)`). No hardcodear `C:\Planos`.

## Flujo de usuario

1. **Inicio:** dashboard de sitios en `sitios/` + subir croquis (imagen/PDF).
2. **Datos (editables siempre):** formulario con Tab; un botón Enviar / Guardar cambios.
   Orden lógico: clave → nombre sitio → ancho/fondo predio → tipo torre → base → altura.
3. **Torre:** siempre hay al menos una. Opcional: **segunda torre** (mismo sitio → dos elevaciones).
   Tipos: `autosoportada`, `monopolo`, `arriostrada` (anclajes a 2 m).
4. **Equipos en predio:** rectángulo (ancho×largo) o polígono (check + lista de aristas en m).
5. **Equipos en torre:** MW / RF / soporte vacío — **torre 1 o 2**, altura y pata A/B/C.
6. **Ubicar:** arrastrar piezas, giro con snap a 0/90/180/270 (±10°), vértices de polígono libres; al soltar se miden aristas reales.
7. **Puerta:** ≤ 1.5 m = un ala; > 1.5 m = **portón de doble ala hacia afuera**.
8. **Exportar:** PDF + DXF de planta y elevación(es); copia en `sitios/<clave>/`.
   Elevaciones: `{clave}-ELEVACION` (torre 1) y `{clave}-ELEVACION-T2` (torre 2).

## Elevación

Dos vistas 2D de la misma torre triangular:

- Cara **PATA A — PATA B**
- Cara **PATA B — PATA C**

Cada accesorio se dibuja en el lado de su pata. Si la pata es **B**, aparece en ambas caras. Etiqueta + cota de altura.

Símbolos aproximados: plato (MW), panel (RF), ménsula (soporte vacío).

## API (resumen)

| Método | Ruta | Uso |
|--------|------|-----|
| GET | `/` | UI |
| GET | `/api/sitios` | Lista sitios guardados |
| POST | `/api/sitios/<clave>` | Abrir sitio como sesión editable |
| GET | `/api/sitios/<clave>/file/<nombre>` | Archivo del sitio |
| POST | `/api/subir` | Nuevo croquis |
| GET | `/api/sesion/<id>` | Estado sesión |
| POST | `/api/sesion/<id>/respuestas` | Guardar lote de datos (formulario) |
| POST | `/api/sesion/<id>/equipo` | Agregar equipo de predio |
| POST | `/api/sesion/<id>/torre_equipo` | Agregar MW/RF/soporte (`tipo`, `pata`, `altura`) |
| POST | `/api/sesion/<id>/torre_equipo/<id>` | Quitar accesorio de torre |
| POST | `/api/sesion/<id>/preparar` | Armar piezas |
| POST | `/api/sesion/<id>/ubicar` | Guardar layout |
| POST | `/api/sesion/<id>/exportar` | PDF + DXF + archivar sitio |

## Persistencia de sitios

Al exportar se escribe `sitios/<clave>/`:

- `croquis.png`, `sesion.json`, `meta.json`
- `{clave}-PLANTA.pdf` / `.dxf`
- `{clave}-ELEVACION.pdf` / `.dxf` (si hay torre)

Desde el dashboard: Editar reabre la sesión; se pueden cambiar datos (incluida altura de torre) y reexportar.

## Reglas de dominio

- La **cota escrita manda** sobre el trazo del croquis.
- Un solo hueco en una cadena se puede cerrar; varios huecos no se inventan.
- Hoy **no hay OCR**: croquis “conocido” (heurística nombre/`croquis` o ~900×1600) carga plantilla 1036; el resto es modo preguntas.
- Servidor solo en `127.0.0.1`.

## Dirección de producto (acordada)

- Generalizar a **cualquier sitio**, no solo PA-CH-1036.
- Salida **PDF y DXF**.
- `resolver.py` / `generar_1036.py` = prototipo; la app (`app/`) es el camino principal.
- Futuro: **OCR/visión** + poder **eliminar** detecciones incorrectas.
- Archivo local por sitio para modificaciones futuras.
- Venv propio del proyecto.

## Convenciones al editar código

- UI y mensajes en español.
- No inventar repartos de cotas ambiguas.
- Al cambiar geometría fuerte (predio / base / tipo torre), se vacían piezas para rearmar al acomodar.
- No commitear `app/sesiones/`, `.venv/`, croquis sueltos ni `TORRES.dwg`. `sitios/` sí va en el repositorio.

## Historial útil de decisiones UX

- Formulario: Tab entre campos; un solo guardar (no botón por cada pregunta). Botón sí en “Agregar equipo” / “Agregar a torre”.
- Datos ya respondidos siguen **editables** al reabrir desde dashboard.
- Snap de rotación magnético a múltiplos de 90°.
- Polígono: edición libre de vértices; al soltar, aristas = medidas reales dibujadas.
