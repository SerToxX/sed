import { FormEvent, useState } from 'react'
import { useAuth } from '../auth'
import { Aviso, Campo } from '../ui'

export default function Login() {
  const { login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault(); setEnviando(true); setError('')
    try { await login(email, password) } catch (err: any) { setError(err.message) } finally { setEnviando(false) }
  }
  return (
    <div className="login">
      <form className="caja" onSubmit={enviar}>
        <h1>Gestión logística</h1>
        <p>Ingresa con tu cuenta para continuar.</p>
        {error && <Aviso>{error}</Aviso>}
        <Campo etiqueta="Correo"><input type="email" value={email} onChange={e => setEmail(e.target.value)} required autoFocus /></Campo>
        <Campo etiqueta="Contraseña"><input type="password" value={password} onChange={e => setPassword(e.target.value)} required /></Campo>
        <button className="btn" style={{ width: '100%' }} disabled={enviando}>{enviando ? 'Ingresando…' : 'Ingresar'}</button>
      </form>
    </div>
  )
}
