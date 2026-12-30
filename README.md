# Anime Satire MVP (Mac Intel + \$0)

Pipeline gratuito para convertir un video de realidad nacional (archivo local o URL) en un **short de anime satírico** con voces en español y subtítulos quemados.

## Arquitectura (\$0)
1. **`src/transcribe.py`** — Descarga opcional (`yt-dlp`) + audio (`ffmpeg`) + transcripción local (`faster-whisper` CPU `int8`).
2. **`src/script_gen.py`** — Convierte la transcripción en `storyboard.json` usando **Agnes AI (`agnes-3.0-flash`)**, Gemini o Groq (*free tier*).
3. **`src/agnes_client.py`** — Genera clips anime 720P gratis (4–12 s) vía **Agnes AI** (`POST /v1/videos` + polling en `/agnesapi`), con reintentos si hay límite RPM.
4. **`src/assets.py`** — Voces neurales en español (`edge-tts`) con prosodia por emoción + clips de Agnes o tarjetas manga `placeholder` (sin API key).
5. **`src/render.py`** — Ensamblaje con `FFmpeg` (`zoom_in`, `zoom_out`, `shake`, `flash`) + subtítulos `.ass` estilo anime + marca `"Sátira / parodia"`.
6. **`n8n_workflow.json`** — Workflow importable en **n8n**.

---

## Instalación (una sola vez, sin Homebrew ni `sudo`)

El instalador de Homebrew ya no soporta Mac Intel, así que `setup.sh` descarga los binarios estáticos de `ffmpeg` y `ffprobe` (`ffmpeg.martin-riedl.de` para macOS Intel `amd64`, con soporte `libass`) directamente dentro de `.venv/bin/`:

```bash
cd /Users/loayza/.gemini/antigravity/scratch/anime-satire-mvp
chmod +x setup.sh
./setup.sh
```

---

## Uso rápido

### 1. Probar el flujo completo SIN API keys (\$0, offline salvo `edge-tts`)
```bash
source .venv/bin/activate
python3 -m src.run_mvp --demo --provider placeholder --aspect 9:16
```
Salida: `output/final_anime_satire.mp4`

### 2. Activar video anime real GRATIS con Agnes AI
1. Crea tu clave gratuita en `https://platform.agnes-ai.com` (sin tarjeta).
2. Edita `.env` y pega:
   ```env
   AGNES_API_KEY=tu_clave_aqui
   ```
3. Prueba primero con el storyboard demo (4 escenas):
   ```bash
   python3 -m src.run_mvp --demo --provider agnes --aspect 9:16
   ```
   *(Tip: si ya generaste `work/latest/assets_agnes/scene_01.mp4`, el script lo reutiliza y no vuelve a gastar tiempo ni cuota).*

### 3. Desde un video real de realidad nacional
```bash
# Archivo local (.mp4, .mov, .mp3, .wav)
python3 -m src.run_mvp --input /ruta/al/video.mp4 --provider agnes --aspect 9:16

# O directamente desde URL
python3 -m src.run_mvp --url "https://..." --provider agnes --aspect 9:16
```

Puedes editar el guion generado en `work/latest/storyboard.json` y volver a correr con `--storyboard work/latest/storyboard.json --provider agnes` para afinar los chistes antes de generar los clips.

---

## Automatizar con n8n (self-hosted gratis)
En **n8n v2.0+**, el nodo `Execute Command` viene desactivado por defecto. Levanta n8n habilitándolo:
```bash
NODES_EXCLUDE="[]" npx n8n
```
*(En Mac Intel con Node v26, si ves errores de versión, usa Docker o Node 22 LTS).*

Luego en n8n: **Workflows → Import from File → `n8n_workflow.json`**.  
En el nodo **Configuración** puedes cambiar:
- `input_flag`: `--demo`, `--input /ruta/video.mp4` o `--url https://...`
- `provider`: `placeholder` o `agnes`
- `aspect`: `9:16` (TikTok/Reels/Shorts) o `16:9` (YouTube)

> **Nota:** marca siempre tus publicaciones como sátira/parodia y evita contenido difamatorio contra personas reales.
