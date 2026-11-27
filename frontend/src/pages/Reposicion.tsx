import { useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, fechaHora, fmt } from '../api'
import { useAuth } from '../auth'
import { Aviso, Campo, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

export default function Reposicion() {
  const { usuario } = useAuth()
  const [horizonte, setHorizonte] = useState(30)
  const sug = useCarga(() => api<any[]>(`/pronosticos/reposicion?horizonte=${horizonte}`), [horizonte])
  const met = useCarga(() => api<any>('/pronosticos/metricas'))
  const prods = useCarga(() => api<any[]>('/productos?limit=1000'))
  const [pid, setPid] = useState('')
  const serie = useCarga(() => (pid ? api<any>(`/pronosticos/producto/${pid}`) : Promise.resolve(null)), [pid])
  const [msg, setMsg] = useState<{ t: 'ok' | 'error' | 'info'; m: string } | null>(null)
  const [corriendo, setCorriendo] = useState(false)
  const puedeComprar = usuario!.rol !== 'ventas'

  async function ejecutar() {
    setCorriendo(true); setMsg({ t: 'info', m: 'Entrenando el modelo y generando pronósticos…' })
    try { const r = await api('/pronosticos/ejecutar', { method: 'POST' }); setMsg({ t: 'ok', m: `Listo: ${r.pronosticos} pronósticos generados (corte de evaluación ${r.corte}).` }); sug.recargar(); met.recargar(); serie.recargar() }
    catch (x: any) { setMsg({ t: 'error', m: x.message }) } finally { setCorriendo(false) }
  }
  async function crearOrden(s: any) {
    if (!s.proveedor_id) { setMsg({ t: 'error', m: `${s.nombre} no tiene proveedor asignado. Asígnalo en Productos.` }); return }
    try { await api('/compras', { method: 'POST', body: { proveedor_id: s.proveedor_id, items: [{ producto_id: s.producto_id, cantidad: s.sugerida }] } })
      setMsg({ t: 'ok', m: `Orden emitida para ${s.nombre} (${s.sugerida} unidades).` }); sug.recargar() } catch (x: any) { setMsg({ t: 'error', m: x.message }) }
  }
  const datos = serie.datos ? [...serie.datos.historico.map((h: any) => ({ fecha: h.fecha, Histórico: h.unidades })), ...serie.datos.pronostico.map((p: any) => ({ fecha: p.fecha, Pronóstico: p.unidades }))] : []

  return (
    <Pagina titulo="Reposición y pronóstico de demanda" acciones={usuario!.rol === 'administrador' && <button className="btn" onClick={ejecutar} disabled={corriendo}>{corriendo ? 'Ejecutando…' : 'Entrenar y pronosticar ahora'}</button>}>
      {msg && <Aviso tipo={msg.t}>{msg.m}</Aviso>}
      <Tarjeta titulo="Qué conviene reponer y cuánto">
        <div className="filtros">
          <Campo etiqueta="Horizonte de cobertura"><select value={horizonte} onChange={e => setHorizonte(Number(e.target.value))}><option value={15}>15 días</option><option value={30}>30 días</option><option value={60}>60 días</option><option value={90}>90 días</option></select></Campo>
        </div>
        <p style={{ fontSize: 12, color: '#5d6b7a', marginTop: 0 }}>Cantidad sugerida = demanda prevista del horizonte + stock de seguridad − stock actual − unidades en tránsito.</p>
        {sug.error && <Aviso>{sug.error}</Aviso>}
        {sug.datos && sug.datos.length === 0 ? <Vacio>Ningún producto necesita reposición por ahora.</Vacio> :
          <div className="tabla-scroll"><table><thead><tr><th>Producto</th><th className="num">Stock</th><th className="num">En tránsito</th><th className="num">Punto de reorden</th><th className="num">Demanda prevista</th><th className="num">Sugerido</th><th>Fuente</th>{puedeComprar && <th></th>}</tr></thead>
            <tbody>{sug.datos?.map(s => <tr key={s.producto_id}><td>{s.sku} · {s.nombre}</td><td className="num">{s.stock}</td><td className="num">{s.en_transito}</td><td className="num">{fmt(s.punto_reorden, 1)}</td><td className="num">{fmt(s.demanda_horizonte, 1)}</td><td className="num"><strong>{s.sugerida}</strong></td><td>{s.fuente}</td>
              {puedeComprar && <td><button className="btn chico" onClick={() => crearOrden(s)}>Crear orden</button></td>}</tr>)}</tbody></table></div>}
      </Tarjeta>

      <div className="rejilla c2">
        <Tarjeta titulo="Demanda diaria: histórico y pronóstico">
          <Campo etiqueta="Producto"><select value={pid} onChange={e => setPid(e.target.value)} style={{ maxWidth: 360 }}><option value="">Selecciona un producto</option>{prods.datos?.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.nombre}</option>)}</select></Campo>
          {!pid ? <Vacio>Elige un producto para ver su curva.</Vacio> : datos.length === 0 ? <Vacio>Sin datos.</Vacio> :
            <ResponsiveContainer width="100%" height={260}><LineChart data={datos}><CartesianGrid stroke="#e8ecf0" /><XAxis dataKey="fecha" tick={{ fontSize: 11 }} minTickGap={30} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><Legend />
              <Line dataKey="Histórico" stroke="#1F4E78" dot={false} strokeWidth={2} connectNulls={false} /><Line dataKey="Pronóstico" stroke="#8a9aab" strokeDasharray="5 4" dot={false} strokeWidth={2} /></LineChart></ResponsiveContainer>}
        </Tarjeta>
        <Tarjeta titulo="Evaluación del modelo">
          {!met.datos?.fecha ? <Vacio>Aún no se ha entrenado el modelo.</Vacio> : <>
            <p style={{ fontSize: 12, color: '#5d6b7a', marginTop: 0 }}>Evaluado el {fechaHora(met.datos.fecha)}. Partición temporal: entrenamiento antes del {met.datos.corte}, prueba desde esa fecha.</p>
            <table><thead><tr><th>Modelo</th><th className="num">MAE</th><th className="num">RMSE</th><th className="num">MAPE (%)</th><th className="num">n</th></tr></thead>
              <tbody>{met.datos.modelos.map((m: any) => <tr key={m.modelo}><td>{({ lightgbm: 'LightGBM', ingenuo: 'Ingenuo (misma semana anterior)', media_movil: 'Promedio móvil 28 días' } as any)[m.modelo]}</td><td className="num">{fmt(m.mae, 3)}</td><td className="num">{fmt(m.rmse, 3)}</td><td className="num">{fmt(m.mape, 1)}</td><td className="num">{fmt(m.n)}</td></tr>)}</tbody></table>
            <p style={{ fontSize: 12, color: '#5d6b7a' }}>El MAPE excluye los días de demanda real igual a cero.</p></>}
        </Tarjeta>
      </div>
    </Pagina>
  )
}
