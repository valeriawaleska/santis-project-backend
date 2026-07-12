# Santi's Project Backend

Convierte la portada de un grupo de lanzamientos de MusicBrainz en una matriz
pixelada que Roblox puede generar como cuadrícula.

## Probar localmente

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Prueba:

```text
http://127.0.0.1:5000/health
http://127.0.0.1:5000/pixelate/10a7cda5-0a73-4c5f-a4bb-0cc0d4c33e23?size=48&colors=12
```

El identificador del ejemplo puede no tener portada. Para una prueba segura, usa el
`id` real devuelto por el buscador de MusicBrainz dentro del juego.

## Respuesta

```json
{
  "success": true,
  "width": 48,
  "height": 48,
  "palette": [{"r": 1, "g": 2, "b": 3}],
  "pixels": [1, 1, 1],
  "counts": [3]
}
```

Los índices de `pixels` empiezan en 1 para que sean fáciles de usar en Luau.
