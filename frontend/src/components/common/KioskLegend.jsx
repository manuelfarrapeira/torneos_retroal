import b from '../../assets/botones/b.png'
import x from '../../assets/botones/x.png'
import y from '../../assets/botones/y.png'
import l from '../../assets/botones/l.png'
import r from '../../assets/botones/r.png'
import select from '../../assets/botones/select.png'
import start from '../../assets/botones/start.png'
import mover from '../../assets/botones/updownleftright.png'

// Leyenda de los botones del mando (solo modo kiosco). Debe coincidir con
// port/torneos/archivos/torneos.sh.keys
const ITEMS = [
  { iconos: [mover], texto: 'Mover ratón' },
  { iconos: [b], texto: 'Clic izquierdo' },
  { iconos: [y], texto: 'Scroll arriba' },
  { iconos: [x], texto: 'Scroll abajo' },
  { iconos: [l], texto: 'Página arriba' },
  { iconos: [r], texto: 'Página abajo' },
  { iconos: [start], texto: 'Recargar' },
  { iconos: [select, start], texto: 'Salir' },
]

export default function KioskLegend() {
  return (
    <div className="kiosk-legend">
      {ITEMS.map((it) => (
        <span className="kiosk-legend-item" key={it.texto}>
          {it.iconos.map((src, i) => <img key={i} src={src} alt="" />)}
          {it.texto}
        </span>
      ))}
    </div>
  )
}
