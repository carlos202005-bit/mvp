from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional

from .config import WHISPER_LANGUAGE, WHISPER_MODEL


def download_video(url: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    output_tpl = str(out_dir / "source.%(ext)s")
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "-f",
        "bv*[height<=720]+ba/b[height<=720]/b",
        "--merge-output-format",
        "mp4",
        "-o",
        output_tpl,
        url,
    ]
    subprocess.run(cmd, check=True)
    matches = sorted(out_dir.glob("source.*"))
    if not matches:
        raise FileNotFoundError("yt-dlp no generó ningún archivo de salida.")
    return matches[0]


def extract_audio(video_path: Path, wav_path: Path) -> Path:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wav_path


def transcribe_media(
    input_path: Path,
    out_dir: Path,
    model_size: Optional[str] = None,
    language: Optional[str] = None,
) -> Dict[str, Any]:
    from faster_whisper import WhisperModel

    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = extract_audio(input_path, out_dir / "audio_16k.wav")

    chosen_model = model_size or WHISPER_MODEL
    chosen_lang = language or WHISPER_LANGUAGE

    print(f"[transcribe] Cargando faster-whisper '{chosen_model}' en CPU (int8)...")
    model = WhisperModel(chosen_model, device="cpu", compute_type="int8")
    segments_iter, info = model.transcribe(
        str(wav_path),
        language=chosen_lang if chosen_lang else None,
        vad_filter=True,
    )

    segments = []
    full_text_parts = []
    for seg in segments_iter:
        text = seg.text.strip()
        if not text:
            continue
        segments.append(
            {
                "start": round(seg.start, 2),
                "end": round(seg.end, 2),
                "text": text,
            }
        )
        full_text_parts.append(text)

    full_text = " ".join(full_text_parts).strip()
    result: Dict[str, Any] = {
        "source": str(input_path),
        "language": info.language,
        "duration": round(info.duration, 2),
        "text": full_text,
        "segments": segments,
    }

    (out_dir / "transcript.txt").write_text(full_text, encoding="utf-8")
    (out_dir / "transcript.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[transcribe] Listo: {len(segments)} segmentos, {result['duration']}s.")
    return result
