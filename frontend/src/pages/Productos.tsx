import { FormEvent, useState } from 'react'
import { api, fechaHora, fmt, soles } from '../api'
import { useAuth } from '../auth'
import { Aviso, Campo, Modal, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

const VACIO = { sku: '', codigo_externo: '', nombre: '', categoria_id: '', proveedor_id: '', precio: '0', costo: '0', activo: true }

export default function Productos() {
  const { usuario } = useAuth()
  const puedeEditar = usuario!.rol !== 'ventas'
  const [q, setQ] = useState('')
  const [soloAlertas, setSoloAlertas] = useState(false)
  const { datos, error, recargar } = useCarga(() => api<any[]>(`/productos?q=${encodeURIComponent(q)}&solo_alertas=${soloAlertas}`), [q, soloAlertas])
  const cats = useCarga(() => api<any[]>('/categorias'))
  const provs = useCarga(() => api<any[]>('/proveedores'))
  const [edit, setEdit] = useState<any | null>(null)
  const [kardex, setKardex] = useState<{ p: any; filas: any[] } | null>(null)
  const [err, setErr] = useState('')

  async function guardar(e: FormEvent) {
    e.preventDefault(); setErr('')
    const b = { ...edit, categoria_id: edit.categoria_id ? Number(edit.categoria_id) : null, proveedor_id: edit.proveedor_id ? Number(edit.proveedor_id) : null,
      codigo_externo: edit.codigo_externo || null, precio: Number(edit.precio), costo: Number(edit.costo) }
    try {
      if (edit.id) await api(`/productos/${edit.id}`, { method: 'PUT', body: b }); else await api('/productos', { method: 'POST', body: b })
      setEdit(null); recargar()
    } catch (x: any) { setErr(x.message) }
  }
  async function verKardex(p: any) { setKardex({ p, filas: await api(`/productos/${p.id}/kardex`) }) }
  const set = (k: string, v: any) => setEdit({ ...edit, [k]: v })

  return (
    <Pagina titulo="Productos" acciones={puedeEditar && <button className="btn" onClick={() => { setErr(''); setEdit({ ...VACIO }) }}>Nuevo producto</button>}>
      <Tarjeta>
        <div className="filtros">
          <input placeholder="Buscar por nombre o SKU" value={q} onChange={e => setQ(e.target.value)} style={{ minWidth: 240 }} />
          <label><input type="checkbox" checked={soloAlertas} onChange={e => setSoloAlertas(e.target.checked)} /> Solo en alerta de reposición</label>
        </div>
        {error && <Aviso>{error}</Aviso>}
        {datos && datos.length === 0 ? <Vacio>No hay productos para mostrar.</Vacio> :
          <div className="tabla-scroll"><table>
            <thead><tr><th>SKU</th><th>Producto</th><th>Categoría</th><th className="num">Precio</th><th className="num">Stock</th><th className="num">Punto de reorden</th><th>Estado</th><th></th></tr></thead>
            <tbody>{datos?.map(p => {
              const alerta = p.punto_reorden > 0 && p.stock_actual <= p.punto_reorden
              return <tr key={p.id}>
                <td>{p.sku}</td><td>{p.nombre}</td><td>{p.categoria_nombre || '—'}</td><td className="num">{soles(p.precio)}</td>
                <td className="num">{fmt(p.stock_actual)}</td><td className="num">{fmt(p.punto_reorden, 1)}</td>
                <td>{alerta ? <span className="etiqueta alerta">Reponer</span> : <span className="etiqueta ok">Normal</span>}</td>
                <td><button className="enlace" onClick={() => verKardex(p)}>Kardex</button>{puedeEditar && <> · <button className="enlace" onClick={() => { setErr(''); setEdit({ ...p, categoria_id: p.categoria_id ?? '', proveedor_id: p.proveedor_id ?? '', codigo_externo: p.codigo_externo ?? '' }) }}>Editar</button></>}</td>
              </tr>
            })}</tbody></table></div>}
      </Tarjeta>

      {edit && <Modal titulo={edit.id ? 'Editar producto' : 'Nuevo producto'} onCerrar={() => setEdit(null)}>
        <form onSubmit={guardar}>
          {err && <Aviso>{err}</Aviso>}
          <div className="fila-campos">
            <Campo etiqueta="SKU"><input value={edit.sku} onChange={e => set('sku', e.target.value)} required /></Campo>
            <Campo etiqueta="Código en Sedia (opcional)"><input value={edit.codigo_externo} onChange={e => set('codigo_externo', e.target.value)} /></Campo>
          </div>
          <Campo etiqueta="Nombre"><input style={{ width: '100%' }} value={edit.nombre} onChange={e => set('nombre', e.target.value)} required /></Campo>
          <div className="fila-campos">
            <Campo etiqueta="Categoría"><select value={edit.categoria_id} onChange={e => set('categoria_id', e.target.value)}><option value="">—</option>{cats.datos?.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}</select></Campo>
            <Campo etiqueta="Proveedor"><select value={edit.proveedor_id} onChange={e => set('proveedor_id', e.target.value)}><option value="">—</option>{provs.datos?.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}</select></Campo>
            <Campo etiqueta="Precio de venta (S/)"><input type="number" step="0.01" min="0" value={edit.precio} onChange={e => set('precio', e.target.value)} required /></Campo>
            <Campo etiqueta="Costo (S/)"><input type="number" step="0.01" min="0" value={edit.costo} onChange={e => set('costo', e.target.value)} required /></Campo>
          </div>
          <label><input type="checkbox" checked={edit.activo} onChange={e => set('activo', e.target.checked)} /> Activo</label>
          <p style={{ color: '#5d6b7a', fontSize: 12 }}>El stock no se edita aquí: cambia con compras, ventas, movimientos y conteos físicos.</p>
          <button className="btn">Guardar</button>
        </form>
      </Modal>}

      {kardex && <Modal titulo={`Kardex · ${kardex.p.nombre}`} onCerrar={() => setKardex(null)}>
        {kardex.filas.length === 0 ? <Vacio>Sin movimientos.</Vacio> : <div className="tabla-scroll" style={{ maxHeight: '55vh' }}><table>
          <thead><tr><th>Fecha</th><th>Tipo</th><th className="num">Cantidad</th><th className="num">Stock</th><th>Motivo</th></tr></thead>
          <tbody>{kardex.filas.map(m => <tr key={m.id}><td>{fechaHora(m.fecha)}</td><td>{m.tipo}</td><td className="num">{m.cantidad > 0 ? '+' : ''}{m.cantidad}</td><td className="num">{m.stock_resultante}</td><td>{m.motivo}{m.referencia ? ` (${m.referencia})` : ''}</td></tr>)}</tbody></table></div>}
      </Modal>}
    </Pagina>
  )
}
