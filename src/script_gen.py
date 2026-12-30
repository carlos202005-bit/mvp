from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

import requests

from .config import (
    AGNES_API_KEY,
    AGNES_BASE_URL,
    AGNES_TEXT_MODEL,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
)

SYSTEM_PROMPT = """Eres un guionista experto en anime cómico y sátira de actualidad (parodia tipo shonen de los 90s / chibi).
Te daré la transcripción de un video real de noticias o declaraciones públicas.
Tu tarea es convertirlo en una parodia GRACIOSA, absurda y exagerada en español (sin insultos graves ni difamación: enfócate en la sátira de excusas, dramatismo épico y tropos de anime; usa personajes ficticios o genéricos como NARRADOR, POLITICO, REPORTERA, VECINO).

Responde ÚNICAMENTE con un JSON válido (sin markdown ni texto extra) con este esquema exacto:
{
  "title": "Título corto y cómico",
  "aspect": "9:16",
  "style": "90s dramatic shonen anime satire, bold cel shading, comedic parody",
  "disclaimer": "Sátira / parodia generada con IA",
  "scenes": [
    {
      "id": 1,
      "character": "NARRADOR",
      "emotion": "epico",
      "dialogue": "Frase corta (máx 22 palabras) en español natural y graciosa",
      "camera_effect": "zoom_in",
      "seconds": 5,
      "anime_prompt": "Detailed ENGLISH visual prompt describing the fictional anime scene, composition, dramatic lighting, anime style, no text"
    }
  ]
}

Reglas:
- Crea entre 4 y 6 escenas (duración total ~25–35 segundos).
- "emotion" debe ser una de: "epico", "dramatico", "shock", "chibi", "sarcastico", "neutral".
- "camera_effect" debe ser una de: "zoom_in", "zoom_out", "shake", "flash".
- "seconds" debe ser un entero entre 4 y 10.
- Cada "anime_prompt" debe ir en INGLÉS, describir personajes FICTICIOS y terminar con "vibrant cel shading, anime satire style, no text".
"""


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise ValueError(f"El LLM no devolvió un JSON válido:\n{raw_text[:500]}")
        return json.loads(match.group(0))


def _call_openai_compat(base_url: str, api_key: str, model: str, user_prompt: str) -> str:
    resp = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "temperature": 0.9,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def _call_gemini(api_key: str, model: str, user_prompt: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = requests.post(
        url,
        params={"key": api_key},
        headers={"Content-Type": "application/json"},
        json={
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.9,
                "responseMimeType": "application/json",
            },
        },
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _normalize_storyboard(data: Dict[str, Any], aspect: str) -> Dict[str, Any]:
    data["aspect"] = aspect
    scenes = data.get("scenes") or []
    if not scenes:
        raise ValueError("El storyboard no contiene escenas.")
    for idx, scene in enumerate(scenes, start=1):
        scene["id"] = idx
        scene["seconds"] = max(4, min(12, int(scene.get("seconds", 5))))
        scene.setdefault("character", "NARRADOR")
        scene.setdefault("emotion", "dramatico")
        scene.setdefault("camera_effect", "zoom_in")
        scene.setdefault("dialogue", "")
        scene.setdefault(
            "anime_prompt",
            "Dramatic 90s anime parody reaction shot, vibrant cel shading, no text",
        )
    data["scenes"] = scenes
    return data


def generate_storyboard(
    transcript_text: str,
    out_path: Path,
    aspect: str = "9:16",
    llm: str = "auto",
) -> Dict[str, Any]:
    user_prompt = (
        f"Formato objetivo: {aspect}.\n"
        f"Transcripción del video de realidad nacional:\n\"\"\"\n{transcript_text}\n\"\"\""
    )

    chosen = llm.lower().strip()
    raw = ""

    if chosen == "auto":
        if AGNES_API_KEY:
            chosen = "agnes"
        elif GEMINI_API_KEY:
            chosen = "gemini"
        elif GROQ_API_KEY:
            chosen = "groq"
        else:
            raise RuntimeError(
                "No hay ninguna API key de LLM configurada (AGNES_API_KEY, GEMINI_API_KEY o GROQ_API_KEY). "
                "Agrega una en .env o usa --demo / --storyboard demo_storyboard.json."
            )

    print(f"[script_gen] Generando guion satírico con proveedor '{chosen}'...")
    if chosen == "agnes":
        raw = _call_openai_compat(AGNES_BASE_URL, AGNES_API_KEY, AGNES_TEXT_MODEL, user_prompt)
    elif chosen == "groq":
        raw = _call_openai_compat(
            "https://api.groq.com/openai/v1", GROQ_API_KEY, GROQ_MODEL, user_prompt
        )
    elif chosen == "gemini":
        raw = _call_gemini(GEMINI_API_KEY, GEMINI_MODEL, user_prompt)
    else:
        raise ValueError(f"Proveedor LLM no soportado: {chosen}")

    storyboard = _normalize_storyboard(_extract_json_object(raw), aspect)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[script_gen] Guardado storyboard con {len(storyboard['scenes'])} escenas en {out_path}.")
    return storyboard
