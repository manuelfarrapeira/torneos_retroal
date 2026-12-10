#!/bin/bash
# Tutoriales en vídeo de Arcades Retroal (YouTube con mpv + yt-dlp, sin navegador)
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
export PATH="$PATH:/userdata/system/bin"
exec python3 /userdata/system/retroal-tutoriales/tutoriales.py
