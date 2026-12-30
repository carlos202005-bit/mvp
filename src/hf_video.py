from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from .config import HF_I2V_SPACE, HF_TOKEN


def _hf_headers(token: Optional[str]) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _resolve_space_host(space_id: str, token: Optional[str]) -> str:
    """Resuelve la URL real del Space usando la API oficial de Hugging Face."""
    if space_id.startswith("http://") or space_id.startswith("https://"):
        return space_id.rstrip("/")

    api_url = f"https://huggingface.co/api/spaces/{space_id}"
    resp = requests.get(api_url, headers=_hf_headers(token), timeout=30)
    if resp.status_code == 404:
        raise RuntimeError(f"El Space de Hugging Face '{space_id}' no existe o es privado (agrega HF_TOKEN en .env).")
    resp.raise_for_status()
    info = resp.json()
    runtime = info.get("runtime") or {}
    stage = runtime.get("stage", "UNKNOWN")
    host = info.get("host") or runtime.get("domain")
    if stage not in ("RUNNING", "RUNNING_BUILDING"):
        print(f"[wan-hf] Aviso: estado del Space '{space_id}' = {stage}")
    if not host:
        slug = space_id.replace("/", "-").replace("_", "-").lower()
        return f"https://{slug}.hf.space"
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/")


def _fetch_gradio_info(host: str, token: Optional[str]) -> Tuple[str, Dict[str, Any]]:
    """Detecta prefijo de API (/gradio_api para Gradio 5+ o raíz para Gradio 4)."""
    for prefix in ("/gradio_api", ""):
        url = f"{host}{prefix}/info"
        resp = requests.get(url, headers=_hf_headers(token), timeout=30)
        if resp.status_code == 200 and "application/json" in resp.headers.get("content-type", ""):
            return prefix, resp.json()
    raise RuntimeError(
        f"No se pudo leer el esquema JSON de la API en {host} "
        f"(último HTTP {resp.status_code}: {resp.text[:200]})."
    )


def _upload_image(host: str, prefix: str, image_path: Path, token: Optional[str]) -> Dict[str, Any]:
    url = f"{host}{prefix}/upload"
    with open(image_path, "rb") as f:
        resp = requests.post(
            url,
            headers=_hf_headers(token),
            files={"files": (image_path.name, f, "image/png")},
            timeout=120,
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Error subiendo imagen a {url} (HTTP {resp.status_code}): {resp.text[:300]}")
    uploaded = resp.json()
    if not uploaded:
        raise RuntimeError(f"Respuesta vacía al subir imagen: {uploaded}")
    first = uploaded[0]
    if isinstance(first, str):
        return {
            "path": first,
            "orig_name": image_path.name,
            "meta": {"_type": "gradio.FileData"},
        }
    return first


def _build_payload_data(
    api_info: Dict[str, Any],
    endpoint_key: str,
    file_data: Dict[str, Any],
    motion_prompt: str,
    steps: int,
    duration_seconds: float,
) -> List[Any]:
    named = api_info.get("named_endpoints") or {}
    endpoint = named.get(endpoint_key)
    if not endpoint:
        available = list(named.keys())
        raise RuntimeError(
            f"El Space no expone el endpoint '{endpoint_key}'. Disponibles: {available}"
        )

    params = endpoint.get("parameters") or []
    values: List[Any] = []
    for p in params:
        pname = str(p.get("parameter_name") or p.get("label") or "").lower()
        ptype = str((p.get("type") or {}).get("type", "")).lower()
        has_default = p.get("parameter_has_default", False)
        default_val = p.get("parameter_default")

        if "image" in pname or ptype == "blob" or "filedata" in str(p.get("python_type", "")).lower():
            values.append(file_data)
        elif pname in ("prompt", "positive_prompt"):
            values.append(motion_prompt)
        elif "negative" in pname:
            values.append(default_val if has_default and default_val is not None else "blurry, static, low quality, distorted")
        elif "step" in pname:
            values.append(int(steps))
        elif "duration" in pname or "second" in pname:
            values.append(float(duration_seconds))
        elif pname == "guidance_scale":
            values.append(1)
        elif pname == "guidance_scale_2":
            values.append(1)
        elif pname == "seed":
            values.append(42)
        elif "randomize" in pname:
            values.append(True)
        elif has_default:
            values.append(default_val)
        else:
            values.append(None)

    return values


def _extract_video_url_or_path(data: Any, host: str, prefix: str) -> Optional[str]:
    if isinstance(data, str):
        if data.startswith("http"):
            return data
        if data.startswith("/"):
            return f"{host}{prefix}/file={data}"
        return None
    if isinstance(data, dict):
        if isinstance(data.get("url"), str) and data["url"].startswith("http"):
            return data["url"]
        if isinstance(data.get("video"), (dict, str)):
            found = _extract_video_url_or_path(data["video"], host, prefix)
            if found:
                return found
        if isinstance(data.get("path"), str):
            return f"{host}{prefix}/file={data['path']}"
    if isinstance(data, list):
        for item in data:
            found = _extract_video_url_or_path(item, host, prefix)
            if found:
                return found
    return None


def _pick_endpoint(api_info: Dict[str, Any]) -> str:
    named = api_info.get("named_endpoints") or {}
    for candidate in ("/generate_video", "/generate", "/predict", "/infer"):
        if candidate in named:
            return candidate
    if named:
        return list(named.keys())[0]
    raise RuntimeError(f"El Space no tiene endpoints nombrados disponibles: {api_info}")


DEFAULT_FALLBACK_SPACES: List[str] = [
    "zerogpu-aoti/wan2-2-fp8da-aoti-faster",
    "Upsampler/wan-2-2-14b-image-to-video",
]


def _run_single_space(
    space_id: str,
    image_path: Path,
    motion_prompt: str,
    out_path: Path,
    duration_seconds: float,
    steps: int,
    token: Optional[str],
) -> Path:
    print(f"[wan-hf] Resolviendo Space '{space_id}'...")
    host = _resolve_space_host(space_id, token)
    prefix, api_info = _fetch_gradio_info(host, token)
    endpoint_key = _pick_endpoint(api_info)
    api_name = endpoint_key.lstrip("/")
    print(f"[wan-hf] Conectado a {host}{prefix}/call/{api_name}")

    file_data = _upload_image(host, prefix, image_path, token)
    payload_data = _build_payload_data(
        api_info=api_info,
        endpoint_key=endpoint_key,
        file_data=file_data,
        motion_prompt=motion_prompt,
        steps=steps,
        duration_seconds=duration_seconds,
    )

    call_url = f"{host}{prefix}/call/{api_name}"
    headers = dict(_hf_headers(token))
    headers["Content-Type"] = "application/json"

    print(f"[wan-hf] Enviando {image_path.name} ({duration_seconds:.1f}s, {steps} steps)...")
    submit_resp = requests.post(call_url, headers=headers, json={"data": payload_data}, timeout=60)
    if submit_resp.status_code != 200:
        raise RuntimeError(f"Error iniciando generación en HF (HTTP {submit_resp.status_code}): {submit_resp.text[:300]}")
    event_id = submit_resp.json().get("event_id")
    if not event_id:
        raise RuntimeError(f"HF no devolvió event_id: {submit_resp.text[:300]}")

    sse_url = f"{call_url}/{event_id}"
    print(f"[wan-hf] Esperando render en ZeroGPU (event_id={event_id})...")
    current_event = ""
    last_lines: List[str] = []
    result_data: Any = None
    with requests.get(sse_url, headers=_hf_headers(token), stream=True, timeout=420) as stream_resp:
        if stream_resp.status_code != 200:
            raise RuntimeError(f"Error leyendo stream SSE (HTTP {stream_resp.status_code}): {stream_resp.text[:300]}")
        for raw_line in stream_resp.iter_lines(decode_unicode=True):
            if raw_line is None:
                continue
            line = raw_line.strip()
            if line:
                last_lines.append(line[:200])
                if len(last_lines) > 8:
                    last_lines.pop(0)
            if line.startswith("event:"):
                current_event = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                raw_json = line.split(":", 1)[1].strip()
                if current_event == "error":
                    ctx = " | ".join(last_lines[-4:])
                    raise RuntimeError(f"Error en ZeroGPU ({space_id}): {raw_json} [{ctx}]")
                if current_event == "complete":
                    try:
                        result_data = json.loads(raw_json)
                    except json.JSONDecodeError:
                        result_data = raw_json
                    break
                elif current_event == "heartbeat":
                    continue

    video_url = _extract_video_url_or_path(result_data, host, prefix)
    if not video_url:
        raise RuntimeError(f"ZeroGPU ({space_id}) no devolvió un enlace de video válido: {result_data}")

    print(f"[wan-hf] Descargando clip animado -> {out_path.name}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(video_url, headers=_hf_headers(token), stream=True, timeout=180) as vid_resp:
        vid_resp.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in vid_resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)

    print(f"[wan-hf] Clip animado listo -> {out_path.name}")
    return out_path


def animate_image_wan(
    image_path: Path,
    prompt: str,
    out_path: Path,
    duration_seconds: float = 3.5,
    steps: int = 6,
    space_id: Optional[str] = None,
    hf_token: Optional[str] = None,
) -> Path:
    """Anima una imagen anime usando Wan 2.2 / LTX en Hugging Face ZeroGPU con fallback automático."""
    import time

    primary = space_id or HF_I2V_SPACE
    token = hf_token or HF_TOKEN or None
    clamped_duration = max(2.0, min(4.0, float(duration_seconds)))

    motion_prompt = (
        f"Smooth 2D anime animation, expressive character movement, subtle lip movement, "
        f"hair and clothes reacting to wind, dynamic camera motion. {prompt}"
    )

    candidates: List[str] = [primary]
    for fb in DEFAULT_FALLBACK_SPACES:
        if fb not in candidates:
            candidates.append(fb)

    errors: List[str] = []
    for idx, candidate in enumerate(candidates):
        try:
            return _run_single_space(
                space_id=candidate,
                image_path=image_path,
                motion_prompt=motion_prompt,
                out_path=out_path,
                duration_seconds=clamped_duration,
                steps=steps,
                token=token,
            )
        except Exception as exc:
            err_msg = f"{candidate}: {exc}"
            errors.append(err_msg)
            print(f"[wan-hf] Falló {err_msg}")
            if idx < len(candidates) - 1:
                print("[wan-hf] Probando siguiente Space gratuito de video en 3s...")
                time.sleep(3)

    raise RuntimeError("Ningún Space gratuito de ZeroGPU respondió:\n- " + "\n- ".join(errors))
