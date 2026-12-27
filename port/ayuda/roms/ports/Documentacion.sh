#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# Documentación en PDF de Arcades Retroal (lista desde la API y visor de PDF del sistema Ayuda)
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
exec python3 /userdata/system/retroal-documentacion/documentacion.py
