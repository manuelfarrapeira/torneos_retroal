#!/bin/bash
# Lanzador del sistema "Ayuda" de EmulationStation (plataforma scripts): los .sh (port de tutoriales)
# se ejecutan directamente y los PDF se abren con el visor propio (visor_pdf.py).
# Todo se ejecuta dentro de un xterm (como el sistema Scripts) para que la app reciba el foco y el mando.
rom=""; prev=""
for a in "$@"; do
  [ "$prev" = "-rom" ] && rom="$a"
  prev="$a"
done
export DISPLAY="${DISPLAY:-:0}"
export SDL_VIDEODRIVER=x11
aqui="$(dirname "$0")"
case "$rom" in
  *.sh) exec xterm -fg black -bg black -e bash -c 'cd ~/; /bin/bash "$1"' _ "$rom" ;;
  *.pdf|*.PDF) exec xterm -fg black -bg black -e python3 "$aqui/visor_pdf.py" "$rom" ;;
  *) exec emulatorlauncher "$@" ;;
esac
