#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# Gestor de perfiles de Batocera (cambiar de usuario, partidas y favoritos por perfil)
export DISPLAY="${DISPLAY:-:0}"
python3 /userdata/system/retroal-gestor-perfiles/gestor_perfiles-v15.py
# Al salir se recarga la lista de juegos (si EmulationStation sigue activo; si se reinició por un cambio de perfil no hace nada)
curl -s -m 30 http://127.0.0.1:1234/reloadgames >/dev/null 2>&1 || true
