import { useEffect, useRef } from 'react'

// Puntero dibujado por la propia web (solo modo kiosco): en Batocera el cursor
// nativo de X no se ve dentro de Firefox, así que se pinta uno siguiendo al ratón.
export default function KioskCursor() {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    const mover = (e) => {
      el.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`
      el.style.display = 'block'
    }
    const ocultar = () => { el.style.display = 'none' }
    // Visible desde el principio (centro) hasta que llegue el primer movimiento
    mover({ clientX: window.innerWidth / 2, clientY: window.innerHeight / 2 })
    const EVENTOS = ['mousemove', 'pointermove', 'mouseover', 'mousedown', 'pointerdown']
    EVENTOS.forEach((n) => window.addEventListener(n, mover, true))
    document.documentElement.addEventListener('mouseleave', ocultar)
    return () => {
      EVENTOS.forEach((n) => window.removeEventListener(n, mover, true))
      document.documentElement.removeEventListener('mouseleave', ocultar)
    }
  }, [])

  return (
    <div ref={ref} className="kiosk-cursor" aria-hidden="true">
      <svg width="28" height="28" viewBox="0 0 28 28">
        <path d="M2 2 L2 22 L7.5 17 L11.5 26 L15 24.5 L11 16 L18.5 16 Z"
          fill="#ffff00" stroke="#000" strokeWidth="2" strokeLinejoin="round" />
      </svg>
    </div>
  )
}
