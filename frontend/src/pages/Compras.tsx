import { FormEvent, useState } from 'react'
import { api, fecha, soles } from '../api'
import { Aviso, Campo, Modal, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

type Linea = { producto_id: string; cantidad: string }

export default function Compras() {
  const [estado, setEstado] = useState('')
  const ordenes = useCarga(() => api<any[]>(`/compras${estado ? `?estado=${estado}` : ''}`), [estado])
  const provs = useCarga(() => api<any[]>('/proveedores'))
  const prods = useCarga(() => api<any[]>('/productos?limit=1000'))
  const [nueva, setNueva] = useState<{ proveedor_id: string; lineas: Linea[] } | null>(null)
  const [det, setDet] = useState<any | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState<{ t: 'ok' | 'error'; m: string } | null>(null)

  async function crear(e: FormEvent) {
    e.preventDefault(); setErr('')
    try { await api('/compras', { method: 'POST', body: { proveedor_id: Number(nueva!.proveedor_id), items: nueva!.lineas.map(l => ({ producto_id: Number(l.producto_id), cantidad: Number(l.cantidad) })) } })
      setNueva(null); ordenes.recargar(); setMsg({ t: 'ok', m: 'Orden emitida.' }) } catch (x: any) { setErr(x.message) }
  }
  async function accion(id: number, a: 'recepcion' | 'cancelar') {
    setMsg(null)
    try { await api(`/compras/${id}/${a}`, { method: 'POST', body: a === 'recepcion' ? {} : undefined }); setDet(null); ordenes.recargar()
      setMsg({ t: 'ok', m: a === 'recepcion' ? 'Mercadería recepcionada: el stock y el TPR se actualizaron.' : 'Orden cancelada.' }) } catch (x: any) { setMsg({ t: 'error', m: x.message }) }
  }
  const setL = (i: number, k: keyof Linea, v: string) => setNueva({ ...nueva!, lineas: nueva!.lineas.map((l, j) => (j === i ? { ...l, [k]: v } : l)) })
  const prov = nueva ? Number(nueva.proveedor_id) : 0
  const productos = prods.datos?.filter(p => !prov || p.proveedor_id === prov || !p.proveedor_id) || []

  return (
    <Pagina titulo="Compras" acciones={<button className="btn" onClick={() => { setErr(''); setNueva({ proveedor_id: '', lineas: [{ producto_id: '', cantidad: '1' }] }) }}>Nueva orden de compra</button>}>
      {msg && <Aviso tipo={msg.t}>{msg.m}</Aviso>}
      <Tarjeta>
        <div className="filtros"><select value={estado} onChange={e => setEstado(e.target.value)}><option value="">Todas</option><option value="emitida">Emitidas</option><option value="recibida">Recibidas</option><option value="cancelada">Canceladas</option></select></div>
        {ordenes.error && <Aviso>{ordenes.error}</Aviso>}
        {ordenes.datos && ordenes.datos.length === 0 ? <Vacio>No hay órdenes de compra.</Vacio> :
          <div className="tabla-scroll"><table><thead><tr><th>N.°</th><th>Proveedor</th><th>Emitida</th><th>Recibida</th><th>Estado</th><th className="num">Unidades</th><th className="num">Total</th><th></th></tr></thead>
            <tbody>{ordenes.datos?.map(o => <tr key={o.id}><td>{o.id}</td><td>{o.proveedor}</td><td>{fecha(o.fecha_emision)}</td><td>{fecha(o.fecha_recepcion)}</td>
              <td><span className={`etiqueta ${o.estado === 'recibida' ? 'ok' : o.estado === 'cancelada' ? 'alerta' : ''}`}>{o.estado}</span></td><td className="num">{o.unidades}</td><td className="num">{soles(o.total)}</td>
              <td><button className="enlace" onClick={async () => setDet(await api(`/compras/${o.id}`))}>Ver</button></td></tr>)}</tbody></table></div>}
      </Tarjeta>

      {nueva && <Modal titulo="Nueva orden de compra" onCerrar={() => setNueva(null)}>
        <form onSubmit={crear}>
          {err && <Aviso>{err}</Aviso>}
          <Campo etiqueta="Proveedor"><select value={nueva.proveedor_id} onChange={e => setNueva({ ...nueva, proveedor_id: e.target.value })} required><option value="">Selecciona</option>{provs.datos?.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></Campo>
          <table className="lineas"><thead><tr><th>Producto</th><th>Cantidad</th><th></th></tr></thead><tbody>
            {nueva.lineas.map((l, i) => <tr key={i}>
              <td><select value={l.producto_id} onChange={e => setL(i, 'producto_id', e.target.value)} required style={{ width: '100%' }}><option value="">Selecciona</option>{productos.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.nombre} (stock {p.stock_actual})</option>)}</select></td>
              <td><input type="number" min="1" value={l.cantidad} onChange={e => setL(i, 'cantidad', e.target.value)} style={{ width: 90 }} required /></td>
              <td>{nueva.lineas.length > 1 && <button type="button" className="enlace" onClick={() => setNueva({ ...nueva, lineas: nueva.lineas.filter((_, j) => j !== i) })}>Quitar</button>}</td></tr>)}
          </tbody></table>
          <p><button type="button" className="btn sec chico" onClick={() => setNueva({ ...nueva, lineas: [...nueva.lineas, { producto_id: '', cantidad: '1' }] })}>Agregar producto</button></p>
          <button className="btn">Emitir orden</button>
        </form>
      </Modal>}

      {det && <Modal titulo={`Orden ${det.id} · ${det.proveedor}`} onCerrar={() => setDet(null)}>
        <table><thead><tr><th>Producto</th><th className="num">Pedido</th><th className="num">Recibido</th><th className="num">Costo</th></tr></thead>
          <tbody>{det.items.map((i: any) => <tr key={i.producto_id}><td>{i.sku} · {i.nombre}</td><td className="num">{i.cantidad}</td><td className="num">{i.cantidad_recibida}</td><td className="num">{soles(i.costo_unitario)}</td></tr>)}</tbody></table>
        <p style={{ textAlign: 'right' }}>Total: <strong>{soles(det.total)}</strong></p>
        {det.estado === 'emitida' && <div className="acciones"><button className="btn" onClick={() => accion(det.id, 'recepcion')}>Recepcionar todo</button><button className="btn sec" onClick={() => accion(det.id, 'cancelar')}>Cancelar orden</button></div>}
      </Modal>}
    </Pagina>
  )
}
