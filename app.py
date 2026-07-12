import io
import os
import re
import time
from typing import Any, Optional

import requests
from flask import Flask, jsonify, request
from PIL import Image, ImageOps

app = Flask(__name__)

MBID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

USER_AGENT = os.getenv(
    "MUSIC_APP_USER_AGENT",
    "SantisProject/0.1 (personal Roblox project)"
)

REQUEST_TIMEOUT_SECONDS = 20
CACHE_TTL_SECONDS = 60 * 60
MAX_CACHE_ITEMS = 100

# Caché sencilla en memoria:
# clave -> {"created_at": float, "payload": dict}
_cache: dict[str, dict[str, Any]] = {}


def clamp_int(raw_value: Optional[str], default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(raw_value) if raw_value is not None else default
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def cache_get(key: str) -> Optional[dict[str, Any]]:
    item = _cache.get(key)
    if not item:
        return None

    if time.time() - item["created_at"] > CACHE_TTL_SECONDS:
        _cache.pop(key, None)
        return None

    return item["payload"]


def cache_set(key: str, payload: dict[str, Any]) -> None:
    if len(_cache) >= MAX_CACHE_ITEMS:
        oldest_key = min(_cache, key=lambda k: _cache[k]["created_at"])
        _cache.pop(oldest_key, None)

    _cache[key] = {
        "created_at": time.time(),
        "payload": payload,
    }


def fetch_cover_image(release_group_id: str) -> Image.Image:
    cover_url = (
        "https://coverartarchive.org/release-group/"
        f"{release_group_id}/front-500"
    )

    response = requests.get(
        cover_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "image/*",
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
        allow_redirects=True,
    )

    if response.status_code == 404:
        raise FileNotFoundError("No se encontró una portada frontal para este álbum.")

    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    if not content_type.startswith("image/"):
        raise ValueError("Cover Art Archive no devolvió una imagen válida.")

    image = Image.open(io.BytesIO(response.content))
    image.load()
    return image.convert("RGB")


def pixelate_image(
    image: Image.Image,
    grid_size: int,
    color_count: int,
) -> dict[str, Any]:
    # Convierte cualquier portada rectangular en un cuadrado recortado desde el centro.
    square = ImageOps.fit(
        image,
        (grid_size, grid_size),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    # Reduce la portada a una paleta limitada.
    quantized = square.quantize(
        colors=color_count,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    )

    raw_palette = quantized.getpalette() or []
    used_indices = sorted(set(quantized.getdata()))
    index_remap = {old_index: new_index + 1 for new_index, old_index in enumerate(used_indices)}

    palette: list[dict[str, int]] = []
    for old_index in used_indices:
        base = old_index * 3
        palette.append({
            "r": raw_palette[base],
            "g": raw_palette[base + 1],
            "b": raw_palette[base + 2],
        })

    # Roblox trabajará con índices desde 1.
    pixels = [index_remap[index] for index in quantized.getdata()]

    counts = [0] * len(palette)
    for color_index in pixels:
        counts[color_index - 1] += 1

    return {
        "width": grid_size,
        "height": grid_size,
        "palette": palette,
        "pixels": pixels,
        "counts": counts,
    }


@app.get("/")
def home():
    return jsonify({
        "name": "Santi's Project Backend",
        "status": "ok",
        "endpoints": {
            "health": "/health",
            "pixelate": "/pixelate/<release-group-id>?size=48&colors=12",
        },
    })


@app.get("/health")
def health():
    return jsonify({"ok": True})


@app.get("/pixelate/<release_group_id>")
def pixelate_release_group(release_group_id: str):
    if not MBID_PATTERN.fullmatch(release_group_id):
        return jsonify({
            "success": False,
            "message": "El identificador de MusicBrainz no es válido.",
        }), 400

    grid_size = clamp_int(request.args.get("size"), 192, 16, 192)
    color_count = clamp_int(request.args.get("colors"), 24, 2, 32)

    cache_key = f"{release_group_id.lower()}:{grid_size}:{color_count}"
    cached = cache_get(cache_key)
    if cached:
        return jsonify(cached)

    try:
        cover = fetch_cover_image(release_group_id)
        processed = pixelate_image(cover, grid_size, color_count)

        payload = {
            "success": True,
            "releaseGroupId": release_group_id,
            **processed,
        }
        cache_set(cache_key, payload)
        return jsonify(payload)

    except FileNotFoundError as exc:
        return jsonify({
            "success": False,
            "message": str(exc),
        }), 404

    except requests.RequestException as exc:
        app.logger.exception("Error descargando la portada")
        return jsonify({
            "success": False,
            "message": "No se pudo descargar la portada.",
            "detail": str(exc),
        }), 502

    except Exception as exc:
        app.logger.exception("Error procesando la portada")
        return jsonify({
            "success": False,
            "message": "No se pudo procesar la portada.",
            "detail": str(exc),
        }), 500


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5001,
        debug=True
    )
