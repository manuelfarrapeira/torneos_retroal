#!/bin/bash
# Grabaciones de partidas (/userdata/screenshots) con nombre del juego, imagen y fecha, reproducidas con mpv
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
exec python3 /userdata/system/retroal-grabaciones/grabaciones.py
