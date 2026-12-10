#!/bin/bash
# Récords de Arcades Retroal (torneito, reto y supertorneos) sin navegador
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
exec python3 /userdata/system/retroal-records/records.py
