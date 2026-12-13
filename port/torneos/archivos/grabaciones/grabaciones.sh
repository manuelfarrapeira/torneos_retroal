#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# Grabaciones de partidas (/userdata/screenshots) con nombre del juego, imagen y fecha, reproducidas con mpv
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
exec python3 /userdata/system/retroal-grabaciones/grabaciones.py
