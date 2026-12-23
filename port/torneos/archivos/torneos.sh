#!/bin/bash
# Oculta la consola (xterm) que abre Batocera: texto negro sobre negro y sin cursor
printf '\033]10;#000000\007\033]11;#000000\007\033[?25l' 2>/dev/null
# Silencia cualquier salida (avisos CRITICAL de flatpak/Firefox) para que no se vea en la consola
exec >/dev/null 2>&1
# Velocidad del puntero movido con la palanca (1.0 = normal, menor = más lento)
VELOCIDAD=0.7

export DISPLAY="${DISPLAY:-:0}"

punteros_evmapy() {
  xinput list 2>/dev/null | grep -E 'evmapy.*slave +pointer' | grep -o 'id=[0-9]*' | cut -d= -f2
}

# El sistema Scripts no pasa por emulatorlauncher: hay que arrancar evmapy a mano
ROM="/userdata/roms/scripts/torneos/- WEB TORNEOS - .sh"
python3 /userdata/system/retroal-records/evmapy-torneos.py "$ROM" >/tmp/evmapy-torneos.log 2>&1 &
EVMAPY_PID=$!
sleep 3

(
  for i in $(seq 1 15); do
    for id in $(punteros_evmapy); do
      xinput set-prop "$id" "libinput Accel Profile Enabled" 0 1 0 2>/dev/null
      xinput set-prop "$id" "Coordinate Transformation Matrix" $VELOCIDAD 0 0 0 $VELOCIDAD 0 0 0 1 2>/dev/null
    done
    sleep 1
  done
) &
AJUSTE_PID=$!

flatpak run org.mozilla.firefox --no-remote -P kiosk-torneos --kiosk "https://torneos.retroal.es/?kiosk=1"

kill $AJUSTE_PID 2>/dev/null
for id in $(punteros_evmapy); do
  xinput set-prop "$id" "libinput Accel Profile Enabled" 1 0 0 2>/dev/null
  xinput set-prop "$id" "Coordinate Transformation Matrix" 1 0 0 0 1 0 0 0 1 2>/dev/null
done
kill $EVMAPY_PID 2>/dev/null
