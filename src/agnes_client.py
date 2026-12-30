from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests

from .config import AGNES_API_KEY, AGNES_BASE_URL, AGNES_IMAGE_MODEL, AGNES_VIDEO_MODEL


class VideoQueueFullError(RuntimeError):
    """Se lanza cuando la cola de video gratuita de Agnes está llena (HTTP 503)."""


def _api_root(base_url: str) -> str:
    clean = base_url.rstrip("/")
    if clean.endswith("/v1"):
        return clean[:-3]
    return clean


def _find_video_url(payload: Dict[str, Any]) -> Optional[str]:
    direct = payload.get("url") or payload.get("video_url")
    if isinstance(direct, str) and direct.startswith("http"):
        return direct
    for key in ("data", "output", "result"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            found = _find_video_url(nested)
            if found:
                return found
    return None


def create_video_task(
    prompt: str,
    seconds: int = 5,
    aspect_ratio: str = "9:16",
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    max_retries: int = 4,
) -> str:
    key = api_key or AGNES_API_KEY
    if not key:
        raise RuntimeError("Falta AGNES_API_KEY en tu .env (crea una gratis en https://platform.agnes-ai.com).")

    url = f"{(base_url or AGNES_BASE_URL).rstrip('/')}/videos"
    chosen_model = model or AGNES_VIDEO_MODEL
    clamped_seconds = max(4, min(12, int(seconds)))
    valid_aspect = aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9") else "9:16"

    payload = {
        "model": chosen_model,
        "mode": "text",
        "prompt": prompt,
        "seconds": str(clamped_seconds),
        "size": "720P",
        "aspect_ratio": valid_aspect,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=60)
            if resp.status_code in (429, 500, 502, 503, 504):
                detail = resp.text.strip().replace("\n", " ")[:240]
                is_queue_full = "video_queue_full" in detail.lower()
                if is_queue_full and attempt == max_retries:
                    raise VideoQueueFullError(f"Agnes AI video queue full: {detail}")
                last_err = (
                    VideoQueueFullError(f"HTTP {resp.status_code}: {detail}")
                    if is_queue_full
                    else RuntimeError(f"HTTP {resp.status_code}: {detail}")
                )
                wait_s = min(60, 10 * attempt)
                print(
                    f"[agnes] HTTP {resp.status_code} (intento {attempt}/{max_retries}): {detail} "
                    f"Esperando {wait_s}s..."
                )
                time.sleep(wait_s)
                continue
            if 400 <= resp.status_code < 500:
                raise RuntimeError(f"Agnes AI rechazó la petición (HTTP {resp.status_code}): {resp.text}")
            resp.raise_for_status()
            data = resp.json()
            video_id = data.get("video_id") or data.get("id")
            if not video_id:
                raise RuntimeError(f"Respuesta inesperada de Agnes POST /videos: {data}")
            return str(video_id)
        except requests.RequestException as exc:
            last_err = exc
            wait_s = min(45, 6 * attempt)
            print(f"[agnes] Error de red ({exc}). Reintentando en {wait_s}s...")
            time.sleep(wait_s)

    raise RuntimeError(f"No se pudo crear la tarea en Agnes AI: {last_err}")


def generate_agnes_image(
    prompt: str,
    out_path: Path,
    aspect_ratio: str = "9:16",
    size: str = "1K",
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Path:
    key = api_key or AGNES_API_KEY
    if not key:
        raise RuntimeError("Falta AGNES_API_KEY en tu .env (crea una gratis en https://platform.agnes-ai.com).")

    url = f"{(base_url or AGNES_BASE_URL).rstrip('/')}/images/generations"
    chosen_model = model or AGNES_IMAGE_MODEL
    valid_ratio = aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1", "4:3", "3:4", "3:2", "2:3", "21:9") else "9:16"
    payload = {
        "model": chosen_model,
        "prompt": prompt,
        "size": size,
        "ratio": valid_ratio,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    print(f"[agnes-img] Generando imagen ({chosen_model}, {size}, {valid_ratio})...")
    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    if 400 <= resp.status_code < 500:
        raise RuntimeError(f"Agnes Image rechazó la petición (HTTP {resp.status_code}): {resp.text}")
    resp.raise_for_status()
    data = resp.json()
    items = data.get("data") or []
    if not items:
        raise RuntimeError(f"Respuesta inesperada de Agnes Images: {data}")
    item = items[0]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if item.get("b64_json"):
        out_path.write_bytes(base64.b64decode(item["b64_json"]))
        return out_path
    img_url = item.get("url")
    if not img_url:
        raise RuntimeError(f"No llegó ni url ni b64_json de Agnes Images: {item}")
    return download_video_file(img_url, out_path)


def poll_video_task(
    video_id: str,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    poll_interval: int = 8,
    timeout_seconds: int = 420,
) -> str:
    key = api_key or AGNES_API_KEY
    chosen_model = model or AGNES_VIDEO_MODEL
    root = _api_root(base_url or AGNES_BASE_URL)
    poll_url = f"{root}/agnesapi"
    headers = {"Authorization": f"Bearer {key}"}

    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        resp = requests.get(
            poll_url,
            params={"video_id": video_id, "model_name": chosen_model},
            headers=headers,
            timeout=60,
        )
        if resp.status_code in (429, 500, 502, 503, 504):
            print(f"[agnes] Poll HTTP {resp.status_code}. Reintentando en {poll_interval}s...")
            time.sleep(poll_interval)
            continue
        resp.raise_for_status()
        data = resp.json()

        status = str(data.get("status", "")).lower()
        progress = data.get("progress")
        video_url = _find_video_url(data)

        if video_url and status in ("", "completed", "succeeded", "success", "done", "finished"):
            return video_url
        if status in ("failed", "error", "cancelled", "canceled"):
            raise RuntimeError(f"Agnes AI falló la tarea {video_id}: {data.get('error') or data}")

        prog_label = f"{progress}%" if progress is not None else "..."
        print(f"[agnes] Tarea {video_id} -> {status or 'processing'} ({prog_label})")
        time.sleep(poll_interval)

    raise TimeoutError(f"Tiempo agotado esperando la tarea {video_id} en Agnes AI ({timeout_seconds}s).")


def download_video_file(url: str, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=180) as resp:
        resp.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
    return out_path


def generate_agnes_clip(
    prompt: str,
    out_path: Path,
    seconds: int = 5,
    aspect_ratio: str = "9:16",
    model: Optional[str] = None,
    max_retries: int = 4,
) -> Path:
    print(f"[agnes] Enviando clip ({seconds}s, 720P, {aspect_ratio})...")
    video_id = create_video_task(
        prompt=prompt,
        seconds=seconds,
        aspect_ratio=aspect_ratio,
        model=model,
        max_retries=max_retries,
    )
    print(f"[agnes] Tarea creada: {video_id}")
    video_url = poll_video_task(video_id=video_id, model=model)
    print(f"[agnes] Descargando {out_path.name}...")
    return download_video_file(video_url, out_path)
