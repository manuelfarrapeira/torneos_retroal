import { useEffect, useRef, useState } from 'react'

const FILAS_ALFA = [
  ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
  ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
  ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', 'ñ'],
  ['z', 'x', 'c', 'v', 'b', 'n', 'm', '.', '-', '_'],
]
const FILAS_NUM = [
  ['1', '2', '3'],
  ['4', '5', '6'],
  ['7', '8', '9'],
  ['.', '0', '-'],
]
const TIPOS_SIN_TECLADO = ['checkbox', 'radio', 'file', 'button', 'submit', 'range', 'color', 'date', 'time', 'datetime-local', 'month', 'week', 'image', 'reset', 'hidden']

export const esModoKiosco = () => {
  try {
    const p = new URLSearchParams(window.location.search).get('kiosk')
    if (p === '1') sessionStorage.setItem('kiosk', '1')
    if (p === '0') sessionStorage.removeItem('kiosk')
    return sessionStorage.getItem('kiosk') === '1'
  } catch {
    return false
  }
}

const esEditable = (el) =>
  el && (el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && !TIPOS_SIN_TECLADO.includes(el.type))) && !el.readOnly && !el.disabled

// Escribe en inputs controlados de React usando el setter nativo
function escribir(el, valor, cursor) {
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, valor)
  el.dispatchEvent(new Event('input', { bubbles: true }))
  try { el.setSelectionRange(cursor, cursor) } catch { /* tipos sin selección (number, email) */ }
}

export default function OnScreenKeyboard() {
  const [el, setEl] = useState(null)
  const [mayus, setMayus] = useState(false)
  const elRef = useRef(null)

  useEffect(() => {
    const onFocus = (e) => {
      if (esEditable(e.target)) {
        elRef.current = e.target
        setEl(e.target)
        setTimeout(() => e.target.scrollIntoView({ block: 'center', behavior: 'smooth' }), 50)
      }
    }
    const onDown = (e) => {
      if (e.target.closest('.osk')) return
      if (!esEditable(e.target)) setEl(null)
    }
    document.addEventListener('focusin', onFocus)
    document.addEventListener('pointerdown', onDown)
    return () => {
      document.removeEventListener('focusin', onFocus)
      document.removeEventListener('pointerdown', onDown)
    }
  }, [])

  useEffect(() => {
    document.body.classList.toggle('osk-abierto', !!el)
    return () => document.body.classList.remove('osk-abierto')
  }, [el])

  if (!el) return null
  const numerico = el.type === 'number'

  const insertar = (txt) => {
    const t = elRef.current
    if (!t) return
    t.focus()
    const val = t.value
    let ini = val.length, fin = val.length
    try {
      if (t.selectionStart != null) { ini = t.selectionStart; fin = t.selectionEnd }
    } catch { /* sin selección */ }
    escribir(t, val.slice(0, ini) + txt + val.slice(fin), ini + txt.length)
  }
  const borrar = () => {
    const t = elRef.current
    if (!t) return
    t.focus()
    const val = t.value
    let ini = val.length, fin = val.length
    try {
      if (t.selectionStart != null) { ini = t.selectionStart; fin = t.selectionEnd }
    } catch { /* sin selección */ }
    if (ini !== fin) escribir(t, val.slice(0, ini) + val.slice(fin), ini)
    else if (ini > 0) escribir(t, val.slice(0, ini - 1) + val.slice(ini), ini - 1)
  }
  const intro = () => {
    const t = elRef.current
    if (t?.tagName === 'TEXTAREA') return insertar('\n')
    const form = t?.form
    if (form?.requestSubmit) form.requestSubmit()
    else t?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    t?.blur()
    setEl(null)
  }
  const cerrar = () => { elRef.current?.blur(); setEl(null) }

  const tecla = (label, accion, cls = '') => (
    <button
      type="button"
      key={label + cls}
      className={`osk-key ${cls}`}
      onPointerDown={(e) => { e.preventDefault(); accion() }}
      onMouseDown={(e) => e.preventDefault()}
    >
      {label}
    </button>
  )

  const filas = numerico ? FILAS_NUM : FILAS_ALFA
  const letra = (c) => (mayus ? c.toUpperCase() : c)

  return (
    <div className="osk" onMouseDown={(e) => e.preventDefault()}>
      {filas.map((fila, i) => (
        <div className="osk-row" key={i}>
          {fila.map((c) => tecla(numerico || i === 0 ? c : letra(c), () => { insertar(numerico || i === 0 ? c : letra(c)); if (mayus) setMayus(false) }))}
        </div>
      ))}
      <div className="osk-row">
        {!numerico && tecla('⇧', () => setMayus((m) => !m), mayus ? 'activa wide' : 'wide')}
        {!numerico && ['@', '/', ':', ',', '!', '?'].map((c) => tecla(c, () => insertar(c)))}
        {tecla('⌫', borrar, 'wide')}
        {tecla('↵', intro, 'wide')}
        {tecla('✕', cerrar, 'wide')}
      </div>
      {!numerico && (
        <div className="osk-row">
          {tecla('ESPACIO', () => insertar(' '), 'space')}
        </div>
      )}
    </div>
  )
}
