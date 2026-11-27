import { useState } from 'react'
import { descargar } from '../api'
import { useAuth } from '../auth'
import { Aviso, Pagina, Tarjeta } from '../ui'

export default function Reportes() {
  const { usuario } = useAuth()
  const [err, setErr] = useState('')
  const go = (p: string, n: string) => descargar(p, n).catch(e => setErr(e.message))
  const hoy = new Date().toISOString().slice(0, 10)
  return (
    <Pagina titulo="Reportes">
      {err && <Aviso>{err}</Aviso>}
      <Tarjeta titulo="Descargas en CSV (se abren en Excel)">
        <div className="acciones" style={{ flexDirection: 'column', alignItems: 'flex-start' }}>
          <div><button className="btn sec" onClick={() => go('/reportes/inventario.csv', `inventario_${hoy}.csv`)}>Inventario valorizado</button> <small>Stock, valor, stock de seguridad y punto de reorden por producto.</small></div>
          <div><button className="btn sec" onClick={() => go('/reportes/reposicion.csv', `reposicion_${hoy}.csv`)}>Reposición sugerida</button> <small>Productos a reponer con la cantidad sugerida.</small></div>
          {usuario!.rol !== 'almacen' && <div><button className="btn sec" onClick={() => go('/reportes/ventas.csv', `ventas_${hoy}.csv`)}>Ventas de los últimos 30 días</button> <small>Detalle por línea, con canal y referencia.</small></div>}
        </div>
      </Tarjeta>
    </Pagina>
  )
}
