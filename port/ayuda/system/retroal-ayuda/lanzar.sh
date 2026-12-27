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

# La música de fondo de EmulationStation sigue sonando mientras se ejecuta un port: se silencian sus
# streams de audio (los de mpv y demás no se tocan) y se restauran al salir.
silenciar_es() {
  pactl list sink-inputs 2>/dev/null | awk '/^Sink Input #/{id=substr($3,2)} /application.name = .*emulationstation/{print id}' |
    while read -r id; do pactl set-sink-input-mute "$id" "$1" >/dev/null 2>&1; done
}
vigilar_es() { while true; do silenciar_es 1; sleep 2; done; }

case "$rom" in
  *.sh|*.pdf|*.PDF)
    vigilar_es &
    VIGILANTE=$!
    trap 'kill $VIGILANTE 2>/dev/null; silenciar_es 0' EXIT
    trap 'exit 143' TERM INT HUP
    case "$rom" in
      *.sh) xterm -fg black -bg black -e bash -c 'cd ~/; /bin/bash "$1"' _ "$rom" ;;
      *) xterm -fg black -bg black -e python3 "$aqui/visor_pdf.py" "$rom" ;;
    esac
    exit $? ;;
  *) exec emulatorlauncher "$@" ;;
esac
