# Planos — guía rápida para agentes

Contexto completo: ver **[CONTEXTO.md](CONTEXTO.md)**.

## Arranque

```bat
Abrir Planos.bat
```

O `.venv\Scripts\python.exe app\server.py` → `http://127.0.0.1:8766`.

## Qué es

App local: croquis de sitios telecom → planta + elevación (PDF y DXF). Persistencia en `sitios/<clave>/`.

## Camino principal

`app/` (server, UI, lectura, exportar) + `generador/dibujar.py`.  
`generador/resolver.py` y `generar_1036.py` son prototipo.

## Reglas cortas

- Paths relativos al repo; `.venv` propio
- Torre siempre (autosoportada / monopolo / arriostrada)
- Elevación: caras A–B y B–C; equipos MW/RF/soporte con pata y altura
- Puerta > 1.5 m = portón doble hacia afuera
- No tocar `TORRES.dwg`; servidor solo local
