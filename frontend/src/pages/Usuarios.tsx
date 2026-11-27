import { FormEvent, useState } from 'react'
import { api } from '../api'
import { Aviso, Campo, Modal, Pagina, Tarjeta, useCarga } from '../ui'

export default function Usuarios() {
  const { datos, error, recargar } = useCarga(() => api<any[]>('/usuarios'))
  const [nuevo, setNuevo] = useState<any | null>(null)
  const [err, setErr] = useState('')

  async function crear(e: FormEvent) {
    e.preventDefault(); setErr('')
    try { await api('/usuarios', { method: 'POST', body: nuevo }); setNuevo(null); recargar() } catch (x: any) { setErr(x.message) }
  }
  async function activar(u: any) {
    try { await api(`/usuarios/${u.id}/activo?activo=${!u.activo}`, { method: 'PATCH' }); recargar() } catch (x: any) { setErr(x.message) }
  }
  const set = (k: string, v: string) => setNuevo({ ...nuevo, [k]: v })
  return (
    <Pagina titulo="Usuarios" acciones={<button className="btn" onClick={() => { setErr(''); setNuevo({ nombre: '', email: '', password: '', rol: 'almacen' }) }}>Nuevo usuario</button>}>
      {(error || (err && !nuevo)) && <Aviso>{error || err}</Aviso>}
      <Tarjeta>
        <div className="tabla-scroll"><table><thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Estado</th><th></th></tr></thead>
          <tbody>{datos?.map(u => <tr key={u.id}><td>{u.nombre}</td><td>{u.email}</td><td>{u.rol}</td><td><span className={`etiqueta ${u.activo ? 'ok' : 'alerta'}`}>{u.activo ? 'Activo' : 'Inactivo'}</span></td>
            <td><button className="enlace" onClick={() => activar(u)}>{u.activo ? 'Desactivar' : 'Activar'}</button></td></tr>)}</tbody></table></div>
      </Tarjeta>
      {nuevo && <Modal titulo="Nuevo usuario" onCerrar={() => setNuevo(null)}>
        <form onSubmit={crear}>
          {err && <Aviso>{err}</Aviso>}
          <Campo etiqueta="Nombre"><input style={{ width: '100%' }} value={nuevo.nombre} onChange={e => set('nombre', e.target.value)} required /></Campo>
          <Campo etiqueta="Correo"><input style={{ width: '100%' }} type="email" value={nuevo.email} onChange={e => set('email', e.target.value)} required /></Campo>
          <div className="fila-campos">
            <Campo etiqueta="Contraseña (mínimo 8)"><input type="password" minLength={8} value={nuevo.password} onChange={e => set('password', e.target.value)} required /></Campo>
            <Campo etiqueta="Rol"><select value={nuevo.rol} onChange={e => set('rol', e.target.value)}><option value="administrador">Administrador</option><option value="almacen">Encargado de almacén</option><option value="ventas">Personal de ventas</option></select></Campo>
          </div>
          <button className="btn">Crear</button>
        </form>
      </Modal>}
    </Pagina>
  )
}
