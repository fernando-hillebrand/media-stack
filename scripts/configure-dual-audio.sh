#!/usr/bin/env bash
# Crea en Sonarr y Radarr el perfil "Infantil (Dual)" + custom formats para
# bajar películas/series con audio en idioma original Y en español.
# Ver docs/AUDIO_DUAL.md para el resto de la configuración (Jellyseerr y Jellyfin).
#
# Uso:
#   bash scripts/configure-dual-audio.sh
#
# Opcional (variables de entorno):
#   PROFILE_NAME="Infantil (Dual)"  BASE_PROFILE="HD-1080p"
#   MIN_SCORE=500  CUTOFF_SCORE=1700
#
# Requiere el stack levantado y configure-base-urls.sh ya corrido
# (usa las URL base /sonarr y /radarr). Idempotente.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

api_key() {
  docker exec "$1" sed -n 's:.*<ApiKey>\(.*\)</ApiKey>.*:\1:p' /config/config.xml
}

url_base() {
  docker exec "$1" sed -n 's:.*<UrlBase>\(.*\)</UrlBase>.*:\1:p' /config/config.xml
}

SONARR_API_KEY="$(api_key sonarr)"
RADARR_API_KEY="$(api_key radarr)"

docker run --rm --network proxy \
  -v "${SCRIPT_DIR}/configure-dual-audio.py:/configure-dual-audio.py:ro" \
  -e SONARR_URL="http://sonarr:8989$(url_base sonarr)" \
  -e SONARR_API_KEY="${SONARR_API_KEY}" \
  -e RADARR_URL="http://radarr:7878$(url_base radarr)" \
  -e RADARR_API_KEY="${RADARR_API_KEY}" \
  -e PROFILE_NAME="${PROFILE_NAME:-Infantil (Dual)}" \
  -e BASE_PROFILE="${BASE_PROFILE:-}" \
  -e MIN_SCORE="${MIN_SCORE:-500}" \
  -e CUTOFF_SCORE="${CUTOFF_SCORE:-1700}" \
  python:3.12-alpine python -I /configure-dual-audio.py
