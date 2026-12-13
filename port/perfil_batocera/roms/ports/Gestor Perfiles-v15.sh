#!/bin/bash
# Gestor de perfiles de Batocera (cambiar de usuario, partidas y favoritos por perfil)
export DISPLAY="${DISPLAY:-:0}"
python3 /userdata/system/gestor-perfiles/gestor_perfiles-v15.py
# Al salir se recarga la lista de juegos (si EmulationStation sigue activo; si se reinició por un cambio de perfil no hace nada)
curl -s -m 30 http://127.0.0.1:1234/reloadgames >/dev/null 2>&1 || true
