from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from .assets import prepare_scene_assets
from .config import DEFAULT_ASPECT, OUTPUT_DIR, ROOT_DIR, WORK_DIR, ensure_dirs
from .render import render_final_video
from .script_gen import generate_storyboard
from .transcribe import download_video, transcribe_media


def check_ffmpeg() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print(
            "ERROR: No se encontró 'ffmpeg' o 'ffprobe'.\n"
            "Ejecuta ./setup.sh (los descarga en .venv/bin sin Homebrew ni sudo) y activa el entorno:\n"
            "  source .venv/bin/activate",
            file=sys.stderr,
        )
        sys.exit(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MVP gratuito: video de realidad nacional -> anime satírico (Agnes AI + edge-tts + FFmpeg)"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Usa demo_storyboard.json incluido.")
    source.add_argument("--storyboard", type=str, help="Ruta a un storyboard.json ya creado.")
    source.add_argument("--input", type=str, help="Ruta a un video/audio local (.mp4, .mov, .mp3, .wav).")
    source.add_argument("--url", type=str, help="Link de video (descarga con yt-dlp).")

    parser.add_argument(
        "--provider",
        choices=["smart", "colab", "agnes", "agnes-wan", "agnes-image", "agnes-auto", "pollinations", "placeholder"],
        default="smart",
        help=(
            "smart (Colab T4 -> Agnes Video -> ZeroGPU opcional -> Agnes Imagen), "
            "colab (keyframe Agnes + animación LTX-Video en tu Google Colab T4 gratis), "
            "agnes (video 720P Agnes), agnes-wan (ZeroGPU Wan 2.2), "
            "agnes-image (imágenes anime + efectos FFmpeg), placeholder (offline)."
        ),
    )
    parser.add_argument(
        "--llm",
        choices=["auto", "agnes", "gemini", "groq"],
        default="auto",
        help="Proveedor LLM gratuito para generar el guion satírico desde la transcripción.",
    )
    parser.add_argument(
        "--aspect",
        choices=["9:16", "16:9"],
        default=DEFAULT_ASPECT,
        help="Formato del video final (default: 9:16 vertical).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(OUTPUT_DIR / "final_anime_satire.mp4"),
        help="Ruta del archivo MP4 final.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Borra la caché previa de este proyecto y regenera guion, voces y clips desde cero.",
    )
    return parser.parse_args()


def _slugify(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower()
    return clean[:48] or "video"


def main() -> None:
    args = parse_args()
    check_ffmpeg()
    ensure_dirs()

    if args.demo:
        job_name = "latest"
    elif args.storyboard:
        sb_path = Path(args.storyboard).expanduser().resolve()
        if sb_path.parent.parent == WORK_DIR:
            job_name = sb_path.parent.name
        else:
            job_name = _slugify(sb_path.stem)
    elif args.input:
        job_name = _slugify(Path(args.input).stem)
    else:
        job_name = "url_job"

    run_dir = WORK_DIR / job_name
    if args.fresh and run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    storyboard_path = run_dir / "storyboard.json"
    print(f"[mvp] Carpeta de trabajo: {run_dir}")

    if args.demo:
        demo_path = ROOT_DIR / "demo_storyboard.json"
        storyboard = json.loads(demo_path.read_text(encoding="utf-8"))
        storyboard["aspect"] = args.aspect
        storyboard_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[mvp] Usando storyboard demo: {storyboard['title']}")
    elif args.storyboard:
        custom_path = Path(args.storyboard).expanduser().resolve()
        storyboard = json.loads(custom_path.read_text(encoding="utf-8"))
        storyboard["aspect"] = args.aspect
        storyboard_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[mvp] Usando storyboard personalizado: {custom_path}")
    else:
        if args.url:
            print(f"[mvp] Descargando video desde {args.url}...")
            media_path = download_video(args.url, run_dir / "download")
        else:
            media_path = Path(args.input).expanduser().resolve()
            if not media_path.exists():
                raise FileNotFoundError(f"No existe el archivo: {media_path}")

        transcript = transcribe_media(media_path, run_dir / "transcript")
        storyboard = generate_storyboard(
            transcript_text=transcript["text"],
            out_path=storyboard_path,
            aspect=args.aspect,
            llm=args.llm,
        )

    assets_dir = run_dir / f"assets_{args.provider}"
    manifest = prepare_scene_assets(
        storyboard=storyboard,
        assets_dir=assets_dir,
        provider=args.provider,
    )

    output_path = Path(args.output).expanduser().resolve()
    if args.output == str(OUTPUT_DIR / "final_anime_satire.mp4") and not args.demo:
        output_path = (OUTPUT_DIR / f"{job_name}_anime.mp4").resolve()
    render_final_video(
        manifest=manifest,
        storyboard=storyboard,
        work_dir=run_dir,
        final_output=output_path,
    )

    print(f"\n=== MVP COMPLETADO ===")
    print(f"Storyboard : {storyboard_path}")
    print(f"Video final: {output_path}")


if __name__ == "__main__":
    main()
