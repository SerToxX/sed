import { FormEvent, useState } from 'react'
import { api, fechaHora, soles } from '../api'
import { Aviso, Campo, Modal, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

type Linea = { producto_id: string; cantidad: string }

export default function Ventas() {
  const [canal, setCanal] = useState('')
  const ventas = useCarga(() => api<any[]>(`/ventas?limit=200${canal ? `&canal_id=${canal}` : ''}`), [canal])
  const canales = useCarga(() => api<any[]>('/canales'))
  const prods = useCarga(() => api<any[]>('/productos?limit=1000'))
  const clientes = useCarga(() => api<any[]>('/clientes?limit=1000'))
  const [nueva, setNueva] = useState<{ canal_id: string; cliente_id: string; lineas: Linea[] } | null>(null)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [det, setDet] = useState<any | null>(null)

  async function guardar(e: FormEvent) {
    e.preventDefault(); setErr('')
    try {
      await api('/ventas', { method: 'POST', body: { canal_id: Number(nueva!.canal_id), cliente_id: nueva!.cliente_id ? Number(nueva!.cliente_id) : null,
        items: nueva!.lineas.map(l => ({ producto_id: Number(l.producto_id), cantidad: Number(l.cantidad) })) } })
      setNueva(null); setOk('Venta registrada.'); ventas.recargar(); prods.recargar()
    } catch (x: any) { setErr(x.message); ventas.recargar() }
  }
  const fisico = canales.datos?.find(c => c.tipo === 'fisico')
  const setL = (i: number, k: keyof Linea, v: string) => setNueva({ ...nueva!, lineas: nueva!.lineas.map((l, j) => (j === i ? { ...l, [k]: v } : l)) })

  return (
    <Pagina titulo="Ventas" acciones={<button className="btn" onClick={() => { setErr(''); setOk(''); setNueva({ canal_id: fisico ? String(fisico.id) : '', cliente_id: '', lineas: [{ producto_id: '', cantidad: '1' }] }) }}>Registrar venta</button>}>
      {ok && <Aviso tipo="ok">{ok}</Aviso>}
      <Tarjeta>
        <div className="filtros">
          <select value={canal} onChange={e => setCanal(e.target.value)}><option value="">Todos los canales</option>{canales.datos?.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}</select>
          <span style={{ color: '#5d6b7a', fontSize: 12 }}>Las ventas de Sedia llegan solas por la integración; aquí se registran las de la tienda física.</span>
        </div>
        {ventas.error && <Aviso>{ventas.error}</Aviso>}
        {ventas.datos && ventas.datos.length === 0 ? <Vacio>No hay ventas.</Vacio> :
          <div className="tabla-scroll"><table><thead><tr><th>N.°</th><th>Fecha</th><th>Canal</th><th>Cliente</th><th>Referencia</th><th className="num">Unidades</th><th className="num">Total</th><th></th></tr></thead>
            <tbody>{ventas.datos?.map(v => <tr key={v.id}><td>{v.id}</td><td>{fechaHora(v.fecha)}</td><td>{v.canal}</td><td>{v.cliente || '—'}</td><td>{v.referencia || '—'}</td><td className="num">{v.unidades}</td><td className="num">{soles(v.total)}</td>
              <td><button className="enlace" onClick={async () => setDet(await api(`/ventas/${v.id}`))}>Detalle</button></td></tr>)}</tbody></table></div>}
      </Tarjeta>

      {nueva && <Modal titulo="Registrar venta" onCerrar={() => setNueva(null)}>
        <form onSubmit={guardar}>
          {err && <Aviso>{err}</Aviso>}
          <div className="fila-campos">
            <Campo etiqueta="Canal"><select value={nueva.canal_id} onChange={e => setNueva({ ...nueva, canal_id: e.target.value })} required><option value="">—</option>{canales.datos?.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}</select></Campo>
            <Campo etiqueta="Cliente (opcional)"><select value={nueva.cliente_id} onChange={e => setNueva({ ...nueva, cliente_id: e.target.value })}><option value="">Sin cliente</option>{clientes.datos?.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}</select></Campo>
          </div>
          <table className="lineas"><thead><tr><th>Producto</th><th>Cantidad</th><th></th></tr></thead><tbody>
            {nueva.lineas.map((l, i) => <tr key={i}>
              <td><select value={l.producto_id} onChange={e => setL(i, 'producto_id', e.target.value)} required style={{ width: '100%' }}><option value="">Selecciona</option>{prods.datos?.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.nombre} (stock {p.stock_actual})</option>)}</select></td>
              <td><input type="number" min="1" value={l.cantidad} onChange={e => setL(i, 'cantidad', e.target.value)} style={{ width: 80 }} required /></td>
              <td>{nueva.lineas.length > 1 && <button type="button" className="enlace" onClick={() => setNueva({ ...nueva, lineas: nueva.lineas.filter((_, j) => j !== i) })}>Quitar</button>}</td></tr>)}
          </tbody></table>
          <p><button type="button" className="btn sec chico" onClick={() => setNueva({ ...nueva, lineas: [...nueva.lineas, { producto_id: '', cantidad: '1' }] })}>Agregar producto</button></p>
          <button className="btn">Registrar</button>
        </form>
      </Modal>}

      {det && <Modal titulo={`Venta ${det.id} · ${det.canal}`} onCerrar={() => setDet(null)}>
        <table><thead><tr><th>Producto</th><th className="num">Cant.</th><th className="num">P. unitario</th></tr></thead>
          <tbody>{det.items.map((i: any) => <tr key={i.producto_id}><td>{i.sku} · {i.nombre}</td><td className="num">{i.cantidad}</td><td className="num">{soles(i.precio_unitario)}</td></tr>)}</tbody></table>
        <p style={{ textAlign: 'right' }}>Total: <strong>{soles(det.total)}</strong></p>
      </Modal>}
    </Pagina>
  )
}
