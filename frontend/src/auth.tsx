import { createContext, useContext, useEffect, useState, ReactNode } from 'react'
import { api, getToken, setToken, Usuario } from './api'

type Ctx = { usuario: Usuario | null; cargando: boolean; login: (e: string, p: string) => Promise<void>; salir: () => void }
const C = createContext<Ctx>(null as any)
export const useAuth = () => useContext(C)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null)
  const [cargando, setCargando] = useState(!!getToken())

  useEffect(() => {
    if (!getToken()) return
    api<Usuario>('/auth/me').then(setUsuario).catch(() => setToken(null)).finally(() => setCargando(false))
  }, [])

  const login = async (email: string, password: string) => {
    const r = await api<{ access_token: string; usuario: Usuario }>('/auth/login', { method: 'POST', body: { email, password } })
    setToken(r.access_token); setUsuario(r.usuario)
  }
  const salir = () => { setToken(null); setUsuario(null) }
  return <C.Provider value={{ usuario, cargando, login, salir }}>{children}</C.Provider>
}
