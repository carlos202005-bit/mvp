from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path
from typing import Any, Dict, List

from .config import ASPECT_DIMENSIONS


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return max(0.5, float(out))


def _ass_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3600000
    ms_total %= 3600000
    m = ms_total // 60000
    ms_total %= 60000
    s = ms_total // 1000
    cs = (ms_total % 1000) // 10
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\n", "\\N")


def write_ass_subtitles(
    items: List[Dict[str, Any]],
    aspect: str,
    disclaimer: str,
    out_path: Path,
) -> Path:
    width, height = ASPECT_DIMENSIONS.get(aspect, ASPECT_DIMENSIONS["9:16"])
    main_font_size = 44 if aspect == "9:16" else 40
    margin_v = 110 if aspect == "9:16" else 56
    wrap_chars = 26 if aspect == "9:16" else 44

    header = f"""[Script Info]
Title: Anime Satire MVP
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: AnimeSub,Arial,{main_font_size},&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,42,42,{margin_v},1
Style: Disclaimer,Arial,20,&H30FFFFFF,&H00FFFFFF,&H00000000,&H60000000,0,0,0,0,100,100,0,0,1,2,0,8,20,20,26,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    total_duration = sum(item["duration"] for item in items)
    lines = [header.rstrip()]

    if disclaimer:
        lines.append(
            f"Dialogue: 0,{_ass_time(0)},{_ass_time(total_duration)},Disclaimer,,0,0,0,,{_escape_ass(disclaimer)}"
        )

    cursor = 0.0
    for item in items:
        scene = item["scene"]
        dur = item["duration"]
        char = str(scene.get("character", "")).upper().strip()
        dialogue = str(scene.get("dialogue", "")).strip()
        wrapped = "\\N".join(textwrap.wrap(dialogue, width=wrap_chars))
        styled_text = (
            f"{{\\c&H003FD2FF&}}{_escape_ass(char)}:\\N{{\\c&H00FFFFFF&}}{_escape_ass(wrapped)}"
            if char
            else _escape_ass(wrapped)
        )
        lines.append(
            f"Dialogue: 1,{_ass_time(cursor)},{_ass_time(cursor + dur - 0.05)},AnimeSub,,0,0,0,,{styled_text}"
        )
        cursor += dur

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def _image_filter(width: int, height: int, duration: float, effect: str, fps: int = 30) -> str:
    frames = max(1, int(round(duration * fps)))
    fx = (effect or "zoom_in").lower().strip()
    if fx == "zoom_out":
        zp = f"zoompan=z='if(lte(on,1),1.15,max(1.0,zoom-0.15/{frames}))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
    elif fx == "shake":
        zp = f"zoompan=z='1.08':x='iw/2-(iw/zoom/2)+sin(on*1.9)*14':y='ih/2-(ih/zoom/2)+cos(on*2.3)*10':d={frames}:s={width}x{height}:fps={fps}"
    elif fx == "flash":
        zp = (
            f"zoompan=z='min(zoom+0.12/{frames},1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps},"
            f"fade=t=in:st=0:d=0.18:color=white"
        )
    else:
        zp = f"zoompan=z='min(zoom+0.12/{frames},1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
    return f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,crop={width * 2}:{height * 2},{zp},format=yuv420p"


def _video_filter(width: int, height: int, effect: str, fps: int = 30) -> str:
    fx = (effect or "zoom_in").lower().strip()
    base = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps}"
    )
    if fx == "flash":
        base += ",fade=t=in:st=0:d=0.18:color=white"
    return f"{base},format=yuv420p"


def render_scene_segment(item: Dict[str, Any], aspect: str, out_path: Path) -> Path:
    width, height = ASPECT_DIMENSIONS.get(aspect, ASPECT_DIMENSIONS["9:16"])
    scene = item["scene"]
    audio_path: Path = item["audio_path"]
    visual_path: Path = item["visual_path"]
    visual_type: str = item["visual_type"]
    effect = str(scene.get("camera_effect", "zoom_in"))

    audio_dur = probe_duration(audio_path)
    duration = round(audio_dur + 0.35, 3)
    item["duration"] = duration

    if visual_type == "image":
        vf = _image_filter(width, height, duration, effect)
        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(visual_path),
            "-i",
            str(audio_path),
            "-vf",
            vf,
            "-af",
            "apad",
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "160k",
            str(out_path),
        ]
    else:
        vf = _video_filter(width, height, effect)
        cmd = [
            "ffmpeg",
            "-y",
            "-stream_loop",
            "-1",
            "-i",
            str(visual_path),
            "-i",
            str(audio_path),
            "-vf",
            vf,
            "-af",
            "apad",
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "160k",
            str(out_path),
        ]

    print(f"[render] Escena {scene['id']} -> {duration:.2f}s ({visual_type}, {effect})")
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_path


def render_final_video(
    manifest: List[Dict[str, Any]],
    storyboard: Dict[str, Any],
    work_dir: Path,
    final_output: Path,
) -> Path:
    aspect = storyboard.get("aspect", "9:16")
    segments_dir = work_dir / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)
    final_output.parent.mkdir(parents=True, exist_ok=True)

    segment_paths: List[Path] = []
    for item in manifest:
        sid = int(item["scene"]["id"])
        seg_path = segments_dir / f"seg_{sid:02d}.mp4"
        render_scene_segment(item, aspect, seg_path)
        segment_paths.append(seg_path)

    concat_list = segments_dir / "concat.txt"
    concat_lines = [f"file '{p.resolve()}'" for p in segment_paths]
    concat_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    raw_joined = work_dir / "joined_raw.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(raw_joined),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    ass_path = write_ass_subtitles(
        items=manifest,
        aspect=aspect,
        disclaimer=str(storyboard.get("disclaimer", "Sátira / parodia")),
        out_path=work_dir / "subtitles.ass",
    )

    # Usamos cwd=work_dir y nombre relativo para evitar problemas de escape en rutas con macOS
    print(f"[render] Quemando subtítulos anime -> {final_output}")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_joined.resolve()),
            "-vf",
            f"ass={ass_path.name}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(final_output.resolve()),
        ],
        cwd=str(work_dir),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"[render] ¡Video final listo! -> {final_output}")
    return final_output
