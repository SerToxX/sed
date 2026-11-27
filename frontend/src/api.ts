export type Usuario = { id: number; nombre: string; email: string; rol: 'administrador' | 'almacen' | 'ventas' }

const KEY = 'logistica_token'
export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t: string | null) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY))

export class ApiError extends Error {
  status: number
  constructor(status: number, msg: string) { super(msg); this.status = status }
}

function mensaje(d: any): string {
  if (!d) return 'Error inesperado'
  if (typeof d.detail === 'string') return d.detail
  if (Array.isArray(d.detail)) return d.detail.map((e: any) => `${(e.loc || []).slice(1).join('.')}: ${e.msg}`).join('; ')
  return 'Error inesperado'
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const h: Record<string, string> = {}
  const t = getToken()
  if (t) h.Authorization = `Bearer ${t}`
  if (opts.body !== undefined) h['Content-Type'] = 'application/json'
  const r = await fetch(`/api${path}`, { method: opts.method || 'GET', headers: h, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined })
  if (r.status === 401 && t) { setToken(null); window.location.href = '/login'; throw new ApiError(401, 'Sesión vencida') }
  const d = await r.json().catch(() => null)
  if (!r.ok) throw new ApiError(r.status, mensaje(d))
  return d as T
}

export async function descargar(path: string, nombre: string) {
  const r = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!r.ok) throw new ApiError(r.status, 'No se pudo generar el reporte')
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a')
  a.href = url; a.download = nombre; a.click()
  URL.revokeObjectURL(url)
}

export const fmt = (n: number | null | undefined, d = 0) =>
  n === null || n === undefined ? '—' : n.toLocaleString('es-PE', { minimumFractionDigits: d, maximumFractionDigits: d })
export const soles = (n: number | null | undefined) => (n === null || n === undefined ? '—' : 'S/ ' + fmt(n, 2))
export const fecha = (s: string | null | undefined) => (s ? new Date(s).toLocaleDateString('es-PE') : '—')
export const fechaHora = (s: string | null | undefined) => (s ? new Date(s).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' }) : '—')
