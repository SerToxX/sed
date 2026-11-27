import { ReactNode, useEffect, useState } from 'react'

export function Pagina({ titulo, acciones, children }: { titulo: string; acciones?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <div className="cabecera"><h1>{titulo}</h1><div className="acciones">{acciones}</div></div>
      {children}
    </div>
  )
}

export function Tarjeta({ titulo, children }: { titulo?: string; children: ReactNode }) {
  return <section className="tarjeta">{titulo && <h2>{titulo}</h2>}{children}</section>
}

export function Kpi({ etiqueta, valor, nota }: { etiqueta: string; valor: string; nota?: string }) {
  return <div className="kpi"><span>{etiqueta}</span><strong>{valor}</strong>{nota && <small>{nota}</small>}</div>
}

export function Modal({ titulo, onCerrar, children }: { titulo: string; onCerrar: () => void; children: ReactNode }) {
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === 'Escape' && onCerrar()
    window.addEventListener('keydown', f); return () => window.removeEventListener('keydown', f)
  }, [onCerrar])
  return (
    <div className="fondo" onMouseDown={onCerrar}>
      <div className="modal" onMouseDown={e => e.stopPropagation()}>
        <div className="modal-cab"><h2>{titulo}</h2><button className="enlace" onClick={onCerrar}>Cerrar</button></div>
        {children}
      </div>
    </div>
  )
}

export function Campo({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return <label className="campo"><span>{etiqueta}</span>{children}</label>
}

export function Aviso({ tipo = 'error', children }: { tipo?: 'error' | 'ok' | 'info'; children: ReactNode }) {
  return <div className={`aviso ${tipo}`}>{children}</div>
}

export function Vacio({ children }: { children: ReactNode }) {
  return <p className="vacio">{children}</p>
}

export function useCarga<T>(f: () => Promise<T>, deps: unknown[] = []) {
  const [datos, setDatos] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [cargando, setCargando] = useState(true)
  const [n, setN] = useState(0)
  useEffect(() => {
    let vivo = true
    setCargando(true)
    f().then(d => { if (vivo) { setDatos(d); setError('') } })
      .catch(e => vivo && setError(e.message))
      .finally(() => vivo && setCargando(false))
    return () => { vivo = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n])
  return { datos, error, cargando, recargar: () => setN(x => x + 1) }
}
