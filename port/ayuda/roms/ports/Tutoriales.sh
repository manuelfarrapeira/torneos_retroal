#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# Tutoriales en vídeo de Arcades Retroal (YouTube con mpv + yt-dlp, sin navegador)
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
export PATH="$PATH:/userdata/system/bin"
exec python3 /userdata/system/retroal-tutoriales/tutoriales.py
