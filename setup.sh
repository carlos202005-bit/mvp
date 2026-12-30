#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"

echo "==> Creando entorno virtual Python (.venv)..."
python3 -m venv .venv
source .venv/bin/activate

echo "==> Verificando ffmpeg y ffprobe (sin Homebrew)..."
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  ARCH="$(uname -m)"
  if [ "$ARCH" = "x86_64" ]; then
    echo "Descargando binarios estáticos de ffmpeg y ffprobe (martin-riedl.de, incluye libass) en .venv/bin..."
    TMP_DIR="$(mktemp -d)"
    trap 'rm -rf "$TMP_DIR"' EXIT

    download_static() {
      local name="$1"
      local url="https://ffmpeg.martin-riedl.de/redirect/latest/macos/amd64/release/${name}.zip"
      local zip_path="$TMP_DIR/${name}.zip"
      echo "  -> $name"
      if ! curl -fsSL -L -o "$zip_path" "$url" || ! unzip -tq "$zip_path" >/dev/null 2>&1; then
        echo "ERROR: No se pudo descargar $name automáticamente desde:"
        echo "  $url"
        echo "Descárgalo manualmente desde https://ffmpeg.martin-riedl.de/ o https://evermeet.cx/ffmpeg/"
        echo "y copia el binario '$name' dentro de: $PROJECT_DIR/.venv/bin/$name"
        exit 1
      fi
      unzip -o -q "$zip_path" -d "$TMP_DIR/extract_${name}"
      local bin_path
      bin_path="$(find "$TMP_DIR/extract_${name}" -type f -name "$name" | head -n 1)"
      if [ -z "$bin_path" ]; then
        echo "ERROR: No se encontró el binario '$name' dentro del ZIP."
        exit 1
      fi
      mv "$bin_path" ".venv/bin/$name"
      chmod +x ".venv/bin/$name"
      xattr -d com.apple.quarantine ".venv/bin/$name" >/dev/null 2>&1 || true
    }

    if [ ! -x ".venv/bin/ffmpeg" ] && ! command -v ffmpeg >/dev/null 2>&1; then
      download_static "ffmpeg"
    fi

    if [ ! -x ".venv/bin/ffprobe" ] && ! command -v ffprobe >/dev/null 2>&1; then
      download_static "ffprobe"
    fi
  else
    echo "ERROR: No se encontró ffmpeg/ffprobe. Instálalo con tu gestor de paquetes."
    exit 1
  fi
fi

echo "==> ffmpeg listo: $(command -v ffmpeg)"
echo "==> Instalando dependencias Python..."
pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "==> Archivo .env creado desde .env.example (agrega tu AGNES_API_KEY cuando la tengas)."
fi

echo ""
echo "¡Listo! Para probar el MVP sin API keys todavía:"
echo "  source .venv/bin/activate"
echo "  python3 -m src.run_mvp --demo --provider placeholder"
echo ""
echo "Cuando agregues AGNES_API_KEY en .env, genera video anime real con:"
echo "  python3 -m src.run_mvp --demo --provider agnes"
echo "  python3 -m src.run_mvp --input /ruta/tu_video.mp4 --provider agnes"
