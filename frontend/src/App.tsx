import { Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import { api } from './api'
import { Aviso, useCarga } from './ui'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Productos from './pages/Productos'
import Inventario from './pages/Inventario'
import Ventas from './pages/Ventas'
import Compras from './pages/Compras'
import Reposicion from './pages/Reposicion'
import Contactos from './pages/Contactos'
import Reportes from './pages/Reportes'
import Usuarios from './pages/Usuarios'

const MENU = [
  { a: '/', t: 'Panel', r: ['administrador', 'almacen', 'ventas'] },
  { a: '/productos', t: 'Productos', r: ['administrador', 'almacen', 'ventas'] },
  { a: '/inventario', t: 'Inventario', r: ['administrador', 'almacen'] },
  { a: '/ventas', t: 'Ventas', r: ['administrador', 'ventas'] },
  { a: '/compras', t: 'Compras', r: ['administrador', 'almacen'] },
  { a: '/reposicion', t: 'Reposición y pronóstico', r: ['administrador', 'almacen', 'ventas'] },
  { a: '/contactos', t: 'Proveedores y clientes', r: ['administrador', 'almacen', 'ventas'] },
  { a: '/reportes', t: 'Reportes', r: ['administrador', 'almacen', 'ventas'] },
  { a: '/usuarios', t: 'Usuarios', r: ['administrador'] },
]

function Shell() {
  const { usuario, salir } = useAuth()
  const { datos: estado } = useCarga(() => api<{ datos_demo: boolean }>('/estado'))
  return (
    <div className="app">
      <aside className="lateral">
        <div className="marca">Gestión logística<small>Proteplus · Sedia y tienda física</small></div>
        <nav>
          {MENU.filter(m => m.r.includes(usuario!.rol)).map(m => (
            <NavLink key={m.a} to={m.a} end={m.a === '/'} className={({ isActive }) => (isActive ? 'activo' : '')}>{m.t}</NavLink>
          ))}
        </nav>
        <div className="usuario">{usuario!.nombre}<br />{usuario!.rol}<br /><button onClick={salir}>Cerrar sesión</button></div>
      </aside>
      <main className="contenido">
        {estado?.datos_demo && <div className="banner-demo">Datos de demostración: este entorno usa datos generados para pruebas. No los uses como resultados de la investigación.</div>}
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/productos" element={<Productos />} />
          <Route path="/inventario" element={<Inventario />} />
          <Route path="/ventas" element={<Ventas />} />
          <Route path="/compras" element={<Compras />} />
          <Route path="/reposicion" element={<Reposicion />} />
          <Route path="/contactos" element={<Contactos />} />
          <Route path="/reportes" element={<Reportes />} />
          <Route path="/usuarios" element={<Usuarios />} />
          <Route path="*" element={<Aviso tipo="info">Página no encontrada.</Aviso>} />
        </Routes>
      </main>
    </div>
  )
}

export default function App() {
  const { usuario, cargando } = useAuth()
  if (cargando) return null
  return (
    <Routes>
      <Route path="/login" element={usuario ? <Navigate to="/" replace /> : <Login />} />
      <Route path="/*" element={usuario ? <Shell /> : <Navigate to="/login" replace />} />
    </Routes>
  )
}
