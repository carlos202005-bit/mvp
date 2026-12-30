from __future__ import annotations

import asyncio
import math
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

from .agnes_client import VideoQueueFullError, generate_agnes_clip, generate_agnes_image
from .colab_client import animate_image_colab, check_colab_health
from .config import ASPECT_DIMENSIONS, COLAB_I2V_URL, get_prosody, get_voice
from .hf_video import animate_image_wan

EMOTION_PALETTE: Dict[str, Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]] = {
    "epico": ((18, 22, 54), (62, 40, 128), (255, 210, 63)),
    "dramatico": ((66, 12, 34), (168, 32, 62), (255, 225, 110)),
    "shock": ((10, 48, 88), (24, 134, 184), (255, 240, 77)),
    "chibi": ((98, 52, 118), (235, 126, 168), (255, 250, 220)),
    "sarcastico": ((24, 46, 44), (58, 108, 92), (245, 212, 92)),
    "neutral": ((30, 34, 44), (70, 78, 98), (240, 240, 240)),
}


def _load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNS.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


async def _synthesize_edge_tts(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_path))


def generate_voice(scene: Dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    voice = get_voice(scene.get("character", "DEFAULT"), scene.get("voice", ""))
    rate, pitch = get_prosody(scene.get("emotion", "neutral"))
    dialogue = str(scene.get("dialogue", "")).strip()
    if not dialogue:
        raise ValueError(f"La escena {scene.get('id')} no tiene diálogo.")
    print(f"[tts] Escena {scene['id']} ({scene.get('character')}, {voice})...")
    asyncio.run(_synthesize_edge_tts(dialogue, voice, rate, pitch, out_path))
    return out_path


def generate_placeholder_card(scene: Dict[str, Any], aspect: str, out_path: Path) -> Path:
    """Genera una tarjeta estilo manga/anime para probar todo el flujo sin API keys."""
    width, height = ASPECT_DIMENSIONS.get(aspect, ASPECT_DIMENSIONS["9:16"])
    emotion = str(scene.get("emotion", "neutral")).lower()
    bg_a, bg_b, accent = EMOTION_PALETTE.get(emotion, EMOTION_PALETTE["neutral"])

    img = Image.new("RGB", (width, height), bg_a)
    draw = ImageDraw.Draw(img)

    # Gradiente vertical simple
    for y in range(height):
        t = y / max(1, height - 1)
        color = (
            int(bg_a[0] + (bg_b[0] - bg_a[0]) * t),
            int(bg_a[1] + (bg_b[1] - bg_a[1]) * t),
            int(bg_a[2] + (bg_b[2] - bg_a[2]) * t),
        )
        draw.line([(0, y), (width, y)], fill=color)

    # Líneas radiales estilo anime/manga (speed lines)
    cx, cy = width // 2, int(height * 0.42)
    outer_r = int(math.hypot(width, height))
    inner_r = int(min(width, height) * 0.24)
    for deg in range(0, 360, 9):
        rad = math.radians(deg)
        x1 = cx + int(math.cos(rad) * inner_r)
        y1 = cy + int(math.sin(rad) * inner_r)
        x2 = cx + int(math.cos(rad) * outer_r)
        y2 = cy + int(math.sin(rad) * outer_r)
        draw.line([(x1, y1), (x2, y2)], fill=(255, 255, 255), width=2 if deg % 18 == 0 else 1)

    # Panel central estilo viñeta
    pad = int(width * 0.08)
    box_top = int(height * 0.22)
    box_bottom = int(height * 0.68)
    draw.rectangle(
        [pad, box_top, width - pad, box_bottom],
        fill=(18, 18, 26),
        outline=accent,
        width=8,
    )

    title_font = _load_font(int(width * 0.075))
    badge_font = _load_font(int(width * 0.042))
    body_font = _load_font(int(width * 0.036))

    header = f"ESCENA {scene['id']}  |  {emotion.upper()}"
    draw.text((pad + 28, box_top + 28), header, font=badge_font, fill=accent)

    char_label = str(scene.get("character", "NARRADOR")).upper()
    draw.text((pad + 28, box_top + 96), char_label, font=title_font, fill=(255, 255, 255))

    effect_label = f"EFECTO: {str(scene.get('camera_effect', 'zoom_in')).upper()}  |  MODO MVP"
    draw.text((pad + 28, box_top + 178), effect_label, font=badge_font, fill=(180, 200, 220))

    prompt_preview = str(scene.get("anime_prompt", ""))
    wrapped = textwrap.fill(f"Prompt visual: {prompt_preview}", width=34 if aspect == "9:16" else 56)
    draw.multiline_text((pad + 28, box_top + 250), wrapped, font=body_font, fill=(225, 225, 235), spacing=10)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


def generate_pollinations_image(prompt: str, aspect: str, out_path: Path, seed: int = 42) -> Path:
    import requests

    width, height = ASPECT_DIMENSIONS.get(aspect, ASPECT_DIMENSIONS["9:16"])
    encoded = requests.utils.quote(prompt, safe="")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&seed={seed}&nologo=true&model=flux"
    print(f"[pollinations] Generando imagen ({width}x{height})...")
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(resp.content)
    return out_path


def _build_visual_prompt(scene: Dict[str, Any], storyboard: Dict[str, Any], aspect: str) -> str:
    prompt = str(scene.get("anime_prompt", "")).strip()
    style = str(storyboard.get("style", "")).strip()
    full_prompt = f"{prompt}. Style: {style}" if style else prompt
    if aspect == "9:16":
        full_prompt += ". Vertical 9:16 portrait composition."
    else:
        full_prompt += ". Widescreen 16:9 cinematic composition."
    return full_prompt


def _reuse_or_generate_keyframe(
    assets_dir: Path,
    sid: int,
    full_prompt: str,
    aspect: str,
) -> Path:
    """Reutiliza una imagen anime ya generada en el mismo trabajo (evita gastar llamadas extra)."""
    img_path = assets_dir / f"scene_{sid:02d}.png"
    if img_path.exists():
        print(f"[keyframe] Reutilizando {img_path.name}")
        return img_path

    import shutil

    for sibling in ("assets_agnes-image", "assets_agnes-wan", "assets_colab", "assets_smart"):
        cached = assets_dir.parent / sibling / f"scene_{sid:02d}.png"
        if cached.exists() and cached.resolve() != img_path.resolve():
            shutil.copy2(cached, img_path)
            print(f"[keyframe] Reutilizando {cached.parent.name}/{cached.name}")
            return img_path

    generate_agnes_image(prompt=full_prompt, out_path=img_path, aspect_ratio=aspect)
    return img_path


def _reuse_existing_audio(assets_dir: Path, sid: int, scene: Dict[str, Any]) -> Path:
    audio_path = assets_dir / f"scene_{sid:02d}.mp3"
    if audio_path.exists():
        print(f"[tts] Reutilizando {audio_path.name}")
        return audio_path

    import shutil

    for sibling in ("assets_agnes-wan", "assets_agnes-image", "assets_agnes", "assets_colab", "assets_smart"):
        cached = assets_dir.parent / sibling / f"scene_{sid:02d}.mp3"
        if cached.exists() and cached.resolve() != audio_path.resolve():
            shutil.copy2(cached, audio_path)
            print(f"[tts] Reutilizando {cached.parent.name}/{cached.name}")
            return audio_path

    return generate_voice(scene, audio_path)


def prepare_scene_assets(
    storyboard: Dict[str, Any],
    assets_dir: Path,
    provider: str = "placeholder",
    pause_between_agnes_sec: float = 2.0,
) -> List[Dict[str, Any]]:
    import time

    assets_dir.mkdir(parents=True, exist_ok=True)
    aspect = storyboard.get("aspect", "9:16")
    manifest: List[Dict[str, Any]] = []
    agnes_video_queue_full = False
    zerogpu_exhausted = False
    colab_online = bool(COLAB_I2V_URL) and provider in ("colab", "smart") and check_colab_health()
    if provider == "smart":
        print(
            f"[smart] Orden de animación gratis: "
            f"{'Colab T4 (ONLINE) -> ' if colab_online else 'Colab T4 (offline/sin URL) -> '}"
            f"Agnes Video -> ZeroGPU (opcional) -> Agnes Imagen"
        )

    for idx, scene in enumerate(storyboard["scenes"]):
        sid = int(scene["id"])
        audio_path = _reuse_existing_audio(assets_dir, sid, scene)

        full_prompt = _build_visual_prompt(scene, storyboard, aspect)

        if provider == "agnes":
            visual_path = assets_dir / f"scene_{sid:02d}.mp4"
            if not visual_path.exists():
                generate_agnes_clip(
                    prompt=full_prompt,
                    out_path=visual_path,
                    seconds=int(scene.get("seconds", 5)),
                    aspect_ratio=aspect,
                )
                if idx < len(storyboard["scenes"]) - 1 and pause_between_agnes_sec > 0:
                    time.sleep(pause_between_agnes_sec)
            else:
                print(f"[agnes] Reutilizando {visual_path.name}")
            visual_type = "video"
        elif provider == "agnes-image":
            visual_path = _reuse_or_generate_keyframe(assets_dir, sid, full_prompt, aspect)
            visual_type = "image"
        elif provider == "colab":
            vid_path = assets_dir / f"scene_{sid:02d}.mp4"
            if not vid_path.exists():
                img_path = _reuse_or_generate_keyframe(assets_dir, sid, full_prompt, aspect)
                animate_image_colab(
                    image_path=img_path,
                    prompt=full_prompt,
                    out_path=vid_path,
                    aspect=aspect,
                    seed=100 + sid,
                )
            else:
                print(f"[colab-ltx] Reutilizando {vid_path.name}")
            visual_path, visual_type = vid_path, "video"
        elif provider == "smart":
            vid_path = assets_dir / f"scene_{sid:02d}.mp4"
            if vid_path.exists():
                visual_path, visual_type = vid_path, "video"
                print(f"[smart] Reutilizando {vid_path.name}")
            else:
                img_path = _reuse_or_generate_keyframe(assets_dir, sid, full_prompt, aspect)
                done_video = False

                # 1) Colab T4 gratis (sin esperar cuota diaria de ZeroGPU)
                if colab_online and not done_video:
                    try:
                        animate_image_colab(
                            image_path=img_path,
                            prompt=full_prompt,
                            out_path=vid_path,
                            aspect=aspect,
                            seed=100 + sid,
                        )
                        done_video = True
                    except Exception as exc:
                        print(f"[smart] Colab T4 falló ({exc}). Probando siguiente backend...")
                        colab_online = False

                # 2) Agnes Video (720P gratis si la cola no está llena)
                if not done_video and not agnes_video_queue_full:
                    try:
                        generate_agnes_clip(
                            prompt=full_prompt,
                            out_path=vid_path,
                            seconds=int(scene.get("seconds", 5)),
                            aspect_ratio=aspect,
                            max_retries=2,
                        )
                        done_video = True
                    except VideoQueueFullError:
                        agnes_video_queue_full = True
                        print("[smart] Cola de Agnes Video llena. Probando siguiente backend...")
                    except Exception as exc:
                        print(f"[smart] Agnes Video falló ({exc}). Probando siguiente backend...")

                # 3) ZeroGPU opcional (Wan 2.2 si queda cuota diaria)
                if not done_video and not zerogpu_exhausted:
                    try:
                        animate_image_wan(
                            image_path=img_path,
                            prompt=full_prompt,
                            out_path=vid_path,
                            duration_seconds=min(4.0, float(scene.get("seconds", 3.5))),
                        )
                        done_video = True
                    except Exception as exc:
                        zerogpu_exhausted = True
                        print(f"[smart] ZeroGPU no disponible / sin cuota ({exc}).")

                if done_video:
                    visual_path, visual_type = vid_path, "video"
                else:
                    print("[smart] Usando keyframe anime + efectos FFmpeg para no detener el render.")
                    visual_path, visual_type = img_path, "image"
        elif provider == "agnes-auto":
            vid_path = assets_dir / f"scene_{sid:02d}.mp4"
            img_path = assets_dir / f"scene_{sid:02d}.png"
            if vid_path.exists():
                visual_path, visual_type = vid_path, "video"
                print(f"[agnes] Reutilizando {vid_path.name}")
            elif img_path.exists():
                visual_path, visual_type = img_path, "image"
                print(f"[agnes-img] Reutilizando {img_path.name}")
            elif not agnes_video_queue_full:
                try:
                    generate_agnes_clip(
                        prompt=full_prompt,
                        out_path=vid_path,
                        seconds=int(scene.get("seconds", 5)),
                        aspect_ratio=aspect,
                    )
                    visual_path, visual_type = vid_path, "video"
                except VideoQueueFullError:
                    agnes_video_queue_full = True
                    print("[agnes-auto] Cola de video llena; usando imágenes anime de Agnes (motion-comic)...")
                    generate_agnes_image(prompt=full_prompt, out_path=img_path, aspect_ratio=aspect)
                    visual_path, visual_type = img_path, "image"
            else:
                generate_agnes_image(prompt=full_prompt, out_path=img_path, aspect_ratio=aspect)
                visual_path, visual_type = img_path, "image"
        elif provider == "agnes-wan":
            vid_path = assets_dir / f"scene_{sid:02d}.mp4"
            if not vid_path.exists():
                img_path = _reuse_or_generate_keyframe(assets_dir, sid, full_prompt, aspect)
                animate_image_wan(
                    image_path=img_path,
                    prompt=full_prompt,
                    out_path=vid_path,
                    duration_seconds=min(4.0, float(scene.get("seconds", 3.5))),
                )
            else:
                print(f"[wan-hf] Reutilizando {vid_path.name}")
            visual_path, visual_type = vid_path, "video"
        elif provider == "pollinations":
            visual_path = assets_dir / f"scene_{sid:02d}.jpg"
            if not visual_path.exists():
                generate_pollinations_image(prompt=full_prompt, aspect=aspect, out_path=visual_path, seed=100 + sid)
            else:
                print(f"[pollinations] Reutilizando {visual_path.name}")
            visual_type = "image"
        elif provider == "placeholder":
            visual_path = assets_dir / f"scene_{sid:02d}.png"
            generate_placeholder_card(scene, aspect, visual_path)
            visual_type = "image"
        else:
            raise ValueError(f"Proveedor visual no soportado: {provider}")

        manifest.append(
            {
                "scene": scene,
                "audio_path": audio_path,
                "visual_path": visual_path,
                "visual_type": visual_type,
            }
        )

    return manifest
