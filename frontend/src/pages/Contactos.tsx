import { FormEvent, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Aviso, Campo, Modal, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

export default function Contactos() {
  const { usuario } = useAuth()
  const [tab, setTab] = useState<'proveedores' | 'clientes'>('proveedores')
  const puedeProv = usuario!.rol !== 'ventas'
  const puedeCli = usuario!.rol !== 'almacen'
  const prov = useCarga(() => api<any[]>('/proveedores'))
  const [q, setQ] = useState('')
  const cli = useCarga(() => (puedeCli ? api<any[]>(`/clientes?q=${encodeURIComponent(q)}`) : Promise.resolve([])), [q])
  const [edit, setEdit] = useState<any | null>(null)
  const [err, setErr] = useState('')

  async function guardar(e: FormEvent) {
    e.preventDefault(); setErr('')
    try {
      if (tab === 'proveedores') {
        const b = { ...edit, lead_time_dias: Number(edit.lead_time_dias) }
        edit.id ? await api(`/proveedores/${edit.id}`, { method: 'PUT', body: b }) : await api('/proveedores', { method: 'POST', body: b }); prov.recargar()
      } else { await api('/clientes', { method: 'POST', body: edit }); cli.recargar() }
      setEdit(null)
    } catch (x: any) { setErr(x.message) }
  }
  const set = (k: string, v: any) => setEdit({ ...edit, [k]: v })
  const nuevo = () => { setErr(''); setEdit(tab === 'proveedores' ? { nombre: '', ruc: '', contacto: '', telefono: '', email: '', lead_time_dias: 7, activo: true } : { nombre: '', documento: '', email: '', telefono: '' }) }

  return (
    <Pagina titulo="Proveedores y clientes" acciones={((tab === 'proveedores' && puedeProv) || (tab === 'clientes' && puedeCli)) && <button className="btn" onClick={nuevo}>{tab === 'proveedores' ? 'Nuevo proveedor' : 'Nuevo cliente'}</button>}>
      <div className="filtros">
        <button className={`btn ${tab === 'proveedores' ? '' : 'sec'}`} onClick={() => setTab('proveedores')}>Proveedores</button>
        {puedeCli && <button className={`btn ${tab === 'clientes' ? '' : 'sec'}`} onClick={() => setTab('clientes')}>Clientes</button>}
      </div>
      {tab === 'proveedores' && <Tarjeta>
        {prov.datos && prov.datos.length === 0 ? <Vacio>No hay proveedores.</Vacio> : <div className="tabla-scroll"><table>
          <thead><tr><th>Proveedor</th><th>RUC</th><th>Contacto</th><th>Teléfono</th><th className="num">Lead time (días)</th><th></th></tr></thead>
          <tbody>{prov.datos?.map(p => <tr key={p.id}><td>{p.nombre}</td><td>{p.ruc || '—'}</td><td>{p.contacto || '—'}</td><td>{p.telefono || '—'}</td><td className="num">{p.lead_time_dias}</td>
            <td>{puedeProv && <button className="enlace" onClick={() => { setErr(''); setEdit({ ...p }) }}>Editar</button>}</td></tr>)}</tbody></table></div>}
        <p style={{ fontSize: 12, color: '#5d6b7a' }}>El lead time es un valor de referencia: cuando hay recepciones reales, el sistema usa el promedio de las últimas órdenes recibidas.</p>
      </Tarjeta>}
      {tab === 'clientes' && <Tarjeta>
        <div className="filtros"><input placeholder="Buscar por nombre o documento" value={q} onChange={e => setQ(e.target.value)} style={{ minWidth: 260 }} /></div>
        {cli.datos && cli.datos.length === 0 ? <Vacio>No hay clientes.</Vacio> : <div className="tabla-scroll"><table>
          <thead><tr><th>Cliente</th><th>Documento</th><th>Correo</th><th>Teléfono</th></tr></thead>
          <tbody>{cli.datos?.map(c => <tr key={c.id}><td>{c.nombre}</td><td>{c.documento || '—'}</td><td>{c.email || '—'}</td><td>{c.telefono || '—'}</td></tr>)}</tbody></table></div>}
      </Tarjeta>}

      {edit && <Modal titulo={tab === 'proveedores' ? (edit.id ? 'Editar proveedor' : 'Nuevo proveedor') : 'Nuevo cliente'} onCerrar={() => setEdit(null)}>
        <form onSubmit={guardar}>
          {err && <Aviso>{err}</Aviso>}
          <Campo etiqueta="Nombre"><input style={{ width: '100%' }} value={edit.nombre} onChange={e => set('nombre', e.target.value)} required /></Campo>
          <div className="fila-campos">
            <Campo etiqueta={tab === 'proveedores' ? 'RUC' : 'Documento'}><input value={(tab === 'proveedores' ? edit.ruc : edit.documento) || ''} onChange={e => set(tab === 'proveedores' ? 'ruc' : 'documento', e.target.value)} /></Campo>
            <Campo etiqueta="Teléfono"><input value={edit.telefono || ''} onChange={e => set('telefono', e.target.value)} /></Campo>
            <Campo etiqueta="Correo"><input type="email" value={edit.email || ''} onChange={e => set('email', e.target.value)} /></Campo>
            {tab === 'proveedores' && <><Campo etiqueta="Contacto"><input value={edit.contacto || ''} onChange={e => set('contacto', e.target.value)} /></Campo>
              <Campo etiqueta="Lead time de referencia (días)"><input type="number" min="1" step="0.5" value={edit.lead_time_dias} onChange={e => set('lead_time_dias', e.target.value)} required /></Campo></>}
          </div>
          <button className="btn">Guardar</button>
        </form>
      </Modal>}
    </Pagina>
  )
}
