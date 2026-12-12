#!/bin/bash
# Gestor de perfiles de Batocera (cambiar de usuario, partidas y favoritos por perfil)
export DISPLAY="${DISPLAY:-:0}"
exec python3 /userdata/system/gestor-perfiles/gestor_perfiles-v15.py
