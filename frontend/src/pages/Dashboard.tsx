import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, fmt, soles } from '../api'
import { Aviso, Kpi, Pagina, Tarjeta, Vacio, useCarga } from '../ui'

const COLORES: Record<string, string> = { Sedia: '#1F4E78', 'Tienda física': '#8a9aab' }

export default function Dashboard() {
  const [dias, setDias] = useState(30)
  const { datos: d, error, cargando } = useCarga(() => api<any>(`/dashboard?dias=${dias}`), [dias])
  const canales: string[] = d ? Array.from(new Set(d.por_canal.map((c: any) => c.canal))) : []
  const i = d?.indicadores

  return (
    <Pagina titulo="Panel de indicadores" acciones={
      <select value={dias} onChange={e => setDias(Number(e.target.value))}>
        <option value={30}>Últimos 30 días</option><option value={90}>Últimos 90 días</option><option value={365}>Último año</option>
      </select>}>
      {error && <Aviso>{error}</Aviso>}
      {cargando && !d && <Vacio>Cargando…</Vacio>}
      {d && <>
        <div className="kpis">
          <Kpi etiqueta="TEI (exactitud del inventario)" valor={i.tei === null ? '—' : fmt(i.tei, 1) + ' %'} nota="Conteos físicos del periodo" />
          <Kpi etiqueta="Rotación de inventario" valor={fmt(i.rotacion, 2)} nota={i.dias_inventario ? `${fmt(i.dias_inventario, 0)} días de inventario` : undefined} />
          <Kpi etiqueta="PQS (pedidos no atendidos)" valor={i.pqs === null ? '—' : fmt(i.pqs, 1) + ' %'} nota={`${i.no_atendidos} de ${i.no_atendidos + i.atendidos} pedidos`} />
          <Kpi etiqueta="TPR (reposición)" valor={i.tpr === null ? '—' : fmt(i.tpr, 1) + ' días'} nota="Emisión a recepción" />
          <Kpi etiqueta="Valor del inventario" valor={'S/ ' + fmt(d.valor_inventario, 0)} nota={`${d.productos_activos} productos activos`} />
          <Kpi etiqueta="Alertas de reposición" valor={String(d.alertas_abiertas)} nota="Productos en o bajo el punto de reorden" />
        </div>
        <div className="rejilla c2">
          <Tarjeta titulo="Ventas por día y canal (S/)">
            {d.ventas_por_dia.length === 0 ? <Vacio>Sin ventas en el periodo.</Vacio> :
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={d.ventas_por_dia}><CartesianGrid stroke="#e8ecf0" /><XAxis dataKey="fecha" tick={{ fontSize: 11 }} minTickGap={30} />
                  <YAxis tick={{ fontSize: 11 }} /><Tooltip formatter={(v: number) => soles(v)} /><Legend />
                  {canales.map(c => <Line key={c} type="monotone" dataKey={c} stroke={COLORES[c] || '#555'} dot={false} strokeWidth={2} />)}
                </LineChart>
              </ResponsiveContainer>}
          </Tarjeta>
          <Tarjeta titulo="Productos más vendidos (unidades)">
            {d.top_productos.length === 0 ? <Vacio>Sin ventas en el periodo.</Vacio> :
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={d.top_productos} layout="vertical" margin={{ left: 30 }}><CartesianGrid stroke="#e8ecf0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="nombre" width={150} tick={{ fontSize: 11 }} />
                  <Tooltip /><Bar dataKey="unidades" fill="#1F4E78" />
                </BarChart>
              </ResponsiveContainer>}
          </Tarjeta>
        </div>
        <Tarjeta titulo="Ventas por canal">
          <div className="tabla-scroll"><table><thead><tr><th>Canal</th><th className="num">Ventas</th><th className="num">Total</th></tr></thead>
            <tbody>{d.por_canal.map((c: any) => <tr key={c.canal}><td>{c.canal}</td><td className="num">{fmt(c.ventas)}</td><td className="num">{soles(c.total)}</td></tr>)}</tbody></table></div>
        </Tarjeta>
      </>}
    </Pagina>
  )
}
