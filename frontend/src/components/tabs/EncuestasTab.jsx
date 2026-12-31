import { useEffect, useState } from 'react'
import { API_ENCUESTAS } from '../../api/endpoints'
import { AÑOS_TORNEO, MESES } from '../../utils/constants'
import { fileToDataUrl } from '../../utils/file'

const etiqueta = (e) => `${MESES[e.mes - 1]} ${e.anio}`

function CampoImagen({ titulo, valor, original, onCambio, onError }) {
  async function elegir(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    try {
      onCambio(await fileToDataUrl(file))
    } catch (err) {
      onError(err.message || 'No se pudo leer la imagen')
    }
  }

  return (
    <div className="encuesta-form-imagen">
      <span>{titulo}</span>
      {valor && <img src={valor} alt={titulo} />}
      <div className="encuesta-form-fila">
        <input type="file" accept="image/png,image/jpeg,image/gif,image/webp" onChange={elegir} />
        {valor && <button type="button" className="btn-secundario" onClick={() => onCambio(original ? '' : null)}>QUITAR</button>}
      </div>
    </div>
  )
}

function EncuestaFormulario({ inicial, onGuardar, onCancelar }) {
  const hoy = new Date()
  const [anio, setAnio] = useState(inicial?.anio || hoy.getFullYear())
  const [mes, setMes] = useState(inicial?.mes || hoy.getMonth() + 1)
  const [opciones, setOpciones] = useState(
    inicial?.opciones?.length ? inicial.opciones.map((o) => ({ nombre: o.nombre, votos: o.votos })) : [{ nombre: '', votos: 0 }],
  )
  // Cada imagen: ruta existente, data URL nueva, '' (quitar) o null (sin imagen)
  const [imagen, setImagen] = useState(inicial?.imagen || null)
  const [imagen2, setImagen2] = useState(inicial?.imagen2 || null)
  const [error, setError] = useState('')

  const anios = AÑOS_TORNEO.includes(anio) ? AÑOS_TORNEO : [...AÑOS_TORNEO, anio].sort()

  function cambiar(i, campo, valor) {
    setOpciones((ops) => ops.map((o, j) => (j === i ? { ...o, [campo]: valor } : o)))
  }

  function enviar(e) {
    e.preventDefault()
    const validas = opciones.filter((o) => o.nombre.trim())
    if (validas.length === 0) {
      setError('Añade al menos un juego')
      return
    }
    onGuardar({
      id: inicial?.id,
      anio: Number(anio),
      mes: Number(mes),
      imagen: imagen === null ? undefined : imagen,
      imagen2: imagen2 === null ? undefined : imagen2,
      opciones: validas.map((o) => ({ nombre: o.nombre.trim(), votos: Math.max(0, parseInt(o.votos, 10) || 0) })),
    })
  }

  return (
    <form className="encuesta-form" onSubmit={enviar}>
      <h3 className="form-subtitulo">{inicial ? 'EDITAR ENCUESTA' : 'NUEVA ENCUESTA'}</h3>
      <div className="encuesta-form-fila">
        <label>Año
          <select value={anio} onChange={(e) => setAnio(Number(e.target.value))}>
            {anios.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label>Mes
          <select value={mes} onChange={(e) => setMes(Number(e.target.value))}>
            {MESES.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
          </select>
        </label>
      </div>

      <CampoImagen titulo="Imagen izquierda (opcional)" valor={imagen} original={inicial?.imagen} onCambio={(v) => { setImagen(v); setError('') }} onError={setError} />
      <CampoImagen titulo="Imagen derecha (opcional)" valor={imagen2} original={inicial?.imagen2} onCambio={(v) => { setImagen2(v); setError('') }} onError={setError} />

      <div className="encuesta-form-opciones">
        <span>Juegos y votos</span>
        {opciones.map((o, i) => (
          <div key={i} className="encuesta-form-fila">
            <input
              className="encuesta-input-nombre"
              type="text"
              placeholder="Nombre del juego"
              maxLength={120}
              value={o.nombre}
              onChange={(e) => cambiar(i, 'nombre', e.target.value)}
            />
            <input
              className="encuesta-input-votos"
              type="number"
              min="0"
              value={o.votos}
              onChange={(e) => cambiar(i, 'votos', e.target.value)}
              aria-label="Votos"
            />
            <button type="button" className="borrar sm" onClick={() => setOpciones((ops) => ops.filter((_, j) => j !== i))} data-tooltip="Quitar juego">✕</button>
          </div>
        ))}
        <button type="button" className="btn-secundario" onClick={() => setOpciones((ops) => [...ops, { nombre: '', votos: 0 }])}>+ AÑADIR JUEGO</button>
      </div>

      {error && <p className="error">{error}</p>}
      <div className="acciones-form">
        <button type="submit" className="btn-nuevo">GUARDAR</button>
        <button type="button" className="btn-secundario" onClick={onCancelar}>CANCELAR</button>
      </div>
    </form>
  )
}

function EncuestaVista({ encuesta }) {
  const total = encuesta.opciones.reduce((s, o) => s + o.votos, 0)
  const max = Math.max(0, ...encuesta.opciones.map((o) => o.votos))
  return (
    <div className="encuesta-vista">
      <div className="encuesta-cuerpo">
        {encuesta.imagen && <img className="encuesta-imagen" src={encuesta.imagen} alt={etiqueta(encuesta)} loading="lazy" />}
        <div className="encuesta-contenido">
          <ul className="encuesta-opciones">
            {encuesta.opciones.length === 0 && <li className="vacio">Sin juegos en esta encuesta</li>}
            {encuesta.opciones.map((o) => {
              const pct = total > 0 ? Math.round((o.votos / total) * 100) : 0
              return (
                <li key={o.id} className={`encuesta-opcion${o.votos > 0 && o.votos === max ? ' ganadora' : ''}`}>
                  <div className="encuesta-opcion-cab">
                    <span className="encuesta-opcion-nombre">{o.nombre}</span>
                    <span className="encuesta-opcion-datos">{pct}% · {o.votos}</span>
                  </div>
                  <div className="encuesta-barra"><div className="encuesta-barra-relleno" style={{ width: `${pct}%` }} /></div>
                </li>
              )
            })}
          </ul>
          <p className="encuesta-total">{total} voto{total === 1 ? '' : 's'} en total</p>
        </div>
        {encuesta.imagen2 && <img className="encuesta-imagen encuesta-imagen-der" src={encuesta.imagen2} alt={`Carátula ${etiqueta(encuesta)}`} loading="lazy" />}
      </div>
    </div>
  )
}

export function EncuestasTab({ esAdmin, apiCall, avisarOk, avisarError, setConfirmar }) {
  const [encuestas, setEncuestas] = useState([])
  const [selId, setSelId] = useState(null)
  const [form, setForm] = useState(null) // null | 'nueva' | encuesta

  async function cargar() {
    try {
      const res = await fetch(API_ENCUESTAS)
      const data = await res.json()
      if (Array.isArray(data)) {
        setEncuestas(data)
        return data
      }
    } catch { /* sin conexión */ }
    return []
  }

  useEffect(() => { cargar().then((lista) => setSelId((id) => id ?? lista[0]?.id ?? null)) }, [])

  async function guardar(payload) {
    const { ok, data } = await apiCall(API_ENCUESTAS, payload.id ? 'PUT' : 'POST', payload)
    if (!ok) {
      avisarError(data?.error || 'Error al guardar la encuesta')
      return
    }
    await cargar()
    setSelId(data?.id ?? payload.id)
    setForm(null)
    avisarOk('Encuesta guardada ✔')
  }

  function eliminar(e) {
    setConfirmar({
      titulo: 'ELIMINAR ENCUESTA',
      mensaje: `Se borrará la encuesta de ${etiqueta(e)}.`,
      accion: async () => {
        const { ok, data } = await apiCall(`${API_ENCUESTAS}?id=${e.id}`, 'DELETE')
        if (!ok) {
          avisarError(data?.error || 'Error al eliminar la encuesta')
          return
        }
        const lista = await cargar()
        setSelId(lista[0]?.id ?? null)
        avisarOk('Encuesta eliminada ✔')
      },
    })
  }

  const sel = encuestas.find((e) => e.id === selId) || null

  return (
    <div className="subtab-panel">
      <p className="torneos-total">🗳️ {encuestas.length} encuesta{encuestas.length === 1 ? '' : 's'}</p>
      {esAdmin && !form && <button className="btn-nuevo" onClick={() => setForm('nueva')}>+ NUEVA ENCUESTA</button>}

      {form ? (
        <EncuestaFormulario
          key={form === 'nueva' ? 'nueva' : form.id}
          inicial={form === 'nueva' ? null : form}
          onGuardar={guardar}
          onCancelar={() => setForm(null)}
        />
      ) : (
        <div className="encuestas-layout">
          <select className="encuestas-select" value={selId ?? ''} onChange={(e) => setSelId(Number(e.target.value))}>
            {encuestas.map((e) => <option key={e.id} value={e.id}>🗳️ {etiqueta(e).toUpperCase()}</option>)}
          </select>
          <ul className="encuestas-lista">
            {encuestas.length === 0 && <li className="vacio">No hay encuestas todavía</li>}
            {encuestas.map((e) => (
              <li key={e.id}>
                <button className={e.id === selId ? 'encuesta-item activa' : 'encuesta-item'} onClick={() => setSelId(e.id)}>
                  {etiqueta(e)}
                </button>
              </li>
            ))}
          </ul>
          <div className="encuestas-detalle">
            {sel ? (
              <>
                {esAdmin && (
                  <div className="encuesta-admin">
                    <button className="borrar editar" onClick={() => setForm(sel)} data-tooltip="Editar encuesta" data-tooltip-pos="left">✎</button>
                    <button className="borrar" onClick={() => eliminar(sel)} data-tooltip="Eliminar encuesta" data-tooltip-pos="left">✕</button>
                  </div>
                )}
                <EncuestaVista encuesta={sel} />
              </>
            ) : (
              <span className="vacio">Selecciona una encuesta</span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
