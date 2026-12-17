#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# RustDesk: instalar, ver ID y contraseña y regenerarlos (pygame, con mando)
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
exec python3 /userdata/system/retroal-rustdesk/rustdesk.py
