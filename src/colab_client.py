from __future__ import annotations

from pathlib import Path
from typing import Optional

import requests

from .config import COLAB_I2V_URL


def check_colab_health(base_url: Optional[str] = None, timeout: int = 10) -> bool:
    url = (base_url or COLAB_I2V_URL).rstrip("/")
    if not url:
        return False
    try:
        resp = requests.get(f"{url}/health", timeout=timeout)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def animate_image_colab(
    image_path: Path,
    prompt: str,
    out_path: Path,
    aspect: str = "9:16",
    num_frames: int = 73,
    steps: int = 28,
    seed: int = 42,
    base_url: Optional[str] = None,
) -> Path:
    """Envía una imagen anime a tu Google Colab T4 gratis (LTX-Video + cloudflared)."""
    url = (base_url or COLAB_I2V_URL).rstrip("/")
    if not url:
        raise RuntimeError(
            "Falta COLAB_I2V_URL en .env. Abre colab_ltx_animator.ipynb en Google Colab (GPU T4 gratis) "
            "y pega la URL https://xxxx.trycloudflare.com que imprime la celda 3."
        )

    print(f"[colab-ltx] Animando {image_path.name} en Colab T4 ({aspect}, {num_frames} frames)...")
    with open(image_path, "rb") as f:
        resp = requests.post(
            f"{url}/animate",
            files={"image": (image_path.name, f, "image/png")},
            data={
                "prompt": prompt,
                "aspect": aspect,
                "num_frames": str(num_frames),
                "steps": str(steps),
                "seed": str(seed),
            },
            timeout=600,
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Colab T4 devolvió HTTP {resp.status_code}: {resp.text[:300]}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(resp.content)
    print(f"[colab-ltx] Clip animado listo -> {out_path.name}")
    return out_path
