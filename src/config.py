from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Tuple

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

WORK_DIR = ROOT_DIR / "work"
OUTPUT_DIR = ROOT_DIR / "output"

AGNES_API_KEY = os.getenv("AGNES_API_KEY", "").strip()
AGNES_BASE_URL = os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1").rstrip("/")
AGNES_TEXT_MODEL = os.getenv("AGNES_TEXT_MODEL", "agnes-3.0-flash").strip()
AGNES_IMAGE_MODEL = os.getenv("AGNES_IMAGE_MODEL", "agnes-image-2.1-flash").strip()
AGNES_VIDEO_MODEL = os.getenv("AGNES_VIDEO_MODEL", "agnes-video-2.5-flash").strip()
AGNES_VIDEO_SECONDS = int(os.getenv("AGNES_VIDEO_SECONDS", "5"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small").strip()
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "es").strip()

HF_TOKEN = os.getenv("HF_TOKEN", "").strip()
HF_I2V_SPACE = os.getenv("HF_I2V_SPACE", "zerogpu-aoti/wan2-2-fp8da-aoti-faster").strip()

COLAB_I2V_URL = os.getenv("COLAB_I2V_URL", "").strip().rstrip("/")

DEFAULT_ASPECT = os.getenv("DEFAULT_ASPECT", "9:16").strip()

ASPECT_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
}

# Voces neurales gratuitas en español de edge-tts
VOICE_MAP: Dict[str, str] = {
    "NARRADOR": "es-MX-JorgeNeural",
    "POLITICO": "es-PE-AlexNeural",
    "POLÍTICO": "es-PE-AlexNeural",
    "REPORTERA": "es-MX-DaliaNeural",
    "REPORTERO": "es-CO-GonzaloNeural",
    "VECINO": "es-ES-AlvaroNeural",
    "VECINA": "es-PE-CamilaNeural",
    "JEFE": "es-AR-TomasNeural",
    "DEFAULT": "es-MX-JorgeNeural",
}

# Ajuste de velocidad / tono para enfatizar emociones en sátira anime
EMOTION_PROSODY: Dict[str, Tuple[str, str]] = {
    "epico": ("-6%", "-8Hz"),
    "dramatico": ("+4%", "-3Hz"),
    "shock": ("+14%", "+12Hz"),
    "chibi": ("+10%", "+18Hz"),
    "sarcastico": ("-4%", "-2Hz"),
    "neutral": ("+0%", "+0Hz"),
}


def get_voice(character: str, explicit_voice: str = "") -> str:
    if explicit_voice:
        return explicit_voice
    key = (character or "DEFAULT").upper().strip()
    return VOICE_MAP.get(key, VOICE_MAP["DEFAULT"])


def get_prosody(emotion: str) -> Tuple[str, str]:
    key = (emotion or "neutral").lower().strip()
    return EMOTION_PROSODY.get(key, EMOTION_PROSODY["neutral"])


def ensure_dirs() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
