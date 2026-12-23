#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# Graba la pantalla con ffmpeg: el primer uso inicia la grabación, el siguiente la finaliza
export DISPLAY="${DISPLAY:-:0}"
export XDG_RUNTIME_DIR=/var/run
export SDL_VIDEODRIVER=x11
exec python3 /userdata/system/retroal-grabar-video/grabar-video.py
