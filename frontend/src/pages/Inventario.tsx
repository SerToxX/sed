import { FormEvent, useState } from 'react'
import { api, fechaHora } from '../api'
import { Aviso, Campo, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

export default function Inventario() {
  const prods = useCarga(() => api<any[]>('/productos?limit=1000'))
  const conteos = useCarga(() => api<any[]>('/conteos?limit=50'))
  const [pid, setPid] = useState('')
  const [tipo, setTipo] = useState('entrada')
  const [cant, setCant] = useState('1')
  const [motivo, setMotivo] = useState('')
  const [fis, setFis] = useState('')
  const [msg, setMsg] = useState<{ t: 'ok' | 'error'; m: string } | null>(null)
  const p = prods.datos?.find(x => String(x.id) === pid)

  async function mover(e: FormEvent) {
    e.preventDefault(); setMsg(null)
    try { await api('/movimientos', { method: 'POST', body: { producto_id: Number(pid), tipo, cantidad: Number(cant), motivo: motivo || null } })
      setMsg({ t: 'ok', m: 'Movimiento registrado.' }); setCant('1'); setMotivo(''); prods.recargar() } catch (x: any) { setMsg({ t: 'error', m: x.message }) }
  }
  async function contar(e: FormEvent) {
    e.preventDefault(); setMsg(null)
    try { await api('/conteos', { method: 'POST', body: { producto_id: Number(pid), cantidad_fisica: Number(fis), ajustar: true } })
      setMsg({ t: 'ok', m: 'Conteo registrado y stock ajustado.' }); setFis(''); prods.recargar(); conteos.recargar() } catch (x: any) { setMsg({ t: 'error', m: x.message }) }
  }

  return (
    <Pagina titulo="Inventario">
      {msg && <Aviso tipo={msg.t}>{msg.m}</Aviso>}
      <Tarjeta>
        <Campo etiqueta="Producto">
          <select value={pid} onChange={e => setPid(e.target.value)} style={{ maxWidth: 420 }}>
            <option value="">Selecciona un producto</option>
            {prods.datos?.map(x => <option key={x.id} value={x.id}>{x.sku} · {x.nombre}</option>)}
          </select>
        </Campo>
        {p && <p>Stock actual en el sistema: <strong>{p.stock_actual}</strong> unidades.</p>}
      </Tarjeta>
      <div className="rejilla c2">
        <Tarjeta titulo="Movimiento manual (entrada o salida)">
          <form onSubmit={mover}>
            <div className="fila-campos">
              <Campo etiqueta="Tipo"><select value={tipo} onChange={e => setTipo(e.target.value)}><option value="entrada">Entrada</option><option value="salida">Salida</option></select></Campo>
              <Campo etiqueta="Cantidad"><input type="number" min="1" value={cant} onChange={e => setCant(e.target.value)} required /></Campo>
            </div>
            <Campo etiqueta="Motivo"><input style={{ width: '100%' }} value={motivo} onChange={e => setMotivo(e.target.value)} placeholder="Ej.: devolución, merma, traslado" /></Campo>
            <button className="btn" disabled={!pid}>Registrar</button>
          </form>
        </Tarjeta>
        <Tarjeta titulo="Conteo físico">
          <form onSubmit={contar}>
            <Campo etiqueta="Unidades contadas"><input type="number" min="0" value={fis} onChange={e => setFis(e.target.value)} required /></Campo>
            <p style={{ fontSize: 12, color: '#5d6b7a' }}>Se compara con el stock del sistema (base del indicador TEI) y el stock se ajusta a lo contado.</p>
            <button className="btn" disabled={!pid}>Registrar conteo</button>
          </form>
        </Tarjeta>
      </div>
      <Tarjeta titulo="Últimos conteos físicos">
        {conteos.datos && conteos.datos.length === 0 ? <Vacio>Aún no hay conteos.</Vacio> :
          <div className="tabla-scroll"><table><thead><tr><th>Fecha</th><th>Producto</th><th className="num">Sistema</th><th className="num">Físico</th><th className="num">Diferencia</th></tr></thead>
            <tbody>{conteos.datos?.map(c => <tr key={c.id}><td>{fechaHora(c.fecha)}</td><td>{c.sku} · {c.nombre}</td><td className="num">{c.cantidad_sistema}</td><td className="num">{c.cantidad_fisica}</td><td className="num">{c.cantidad_fisica - c.cantidad_sistema}</td></tr>)}</tbody></table></div>}
      </Tarjeta>
    </Pagina>
  )
}
