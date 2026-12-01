# Planos

App local para convertir croquis de sitios de telecomunicaciones en planos de **planta** y **elevación** (PDF y DXF).

Contexto completo del proyecto: [CONTEXTO.md](CONTEXTO.md).

## Requisitos

- Windows
- Python 3.11+ (probado con 3.13)
- Navegador

## Instalación (primera vez)

En la carpeta del proyecto:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Cómo correr el servidor

### Opción A — doble clic

Ejecuta:

```bat
Abrir Planos.bat
```

Abre el navegador en `http://127.0.0.1:8766`.

### Opción B — terminal

Desde la raíz del repo (`C:\planos`):

```bat
.venv\Scripts\python.exe app\server.py
```

O desde `app`:

```bat
cd app
..\.venv\Scripts\python.exe server.py
```

### URL

| Qué | Valor |
|-----|--------|
| Host | solo local (`127.0.0.1`) |
| Puerto | `8766` |
| Dirección | **http://127.0.0.1:8766** |

Para detener el servidor: `Ctrl+C` en la terminal donde corre, o cierra esa ventana.

## Uso rápido

1. Abre la URL anterior.
2. En el inicio verás el **dashboard** de sitios en `sitios/` y la opción de subir un croquis nuevo.
3. Completa los datos (Tab entre campos → Guardar).
4. Acomoda torre/equipos/puerta.
5. Exporta PDF y DXF; quedan en la sesión y en `sitios/<clave>/`.

## Dependencias

Definidas en `requirements.txt`:

- `pymupdf` — PDF
- `ezdxf` — DXF
- `pillow` — imágenes

## Notas

- Usa el entorno **`.venv` del proyecto**, no otro venv externo.
- Las sesiones temporales están en `app/sesiones/` (no van a git).
- Los sitios guardados están en `sitios/` (versionados en el repo).
