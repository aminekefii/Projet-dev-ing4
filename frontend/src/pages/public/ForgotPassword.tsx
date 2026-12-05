import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { auth } from '../../api'
import { homeFor } from '../../auth/homeFor'
import { useAuth } from '../../auth/useAuth'
import { usePageTitle } from '../../hooks/usePageTitle'

/** New password with the 6-digit code of the authenticator app (no email is sent). */
export default function ForgotPassword() {
  usePageTitle('Forgot Password — TEK-UP Certified Students')
  const { user, ready } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (ready && user) return <Navigate to={homeFor(user.role)} replace />

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    if (password !== confirm) {
      setError('Passwords do not match.')
      setConfirm('')
      return
    }
    setBusy(true)
    try {
      const message = await auth.resetPassword(email, code, password)
      navigate('/login', { replace: true, state: { message } })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The email or code is not correct.')
      setCode('')
      setBusy(false)
    }
  }

  return (
    <div className="login-page section">
      <div className="container">
        <div className="row align-items-center">
          <div className="col-lg-6">
            <div className="login-intro">
              <h6>Forgot your password?</h6>
              <h2>Choose a <em>new</em> password with your <span>authenticator</span> app</h2>
              <p>Open the authenticator app you set up when you created your account and type the 6-digit code it
                shows for TEK-UP Certified Students.</p>
            </div>
          </div>

          <div className="col-lg-6">
            <form className="login-card" onSubmit={onSubmit}>
              <div className="login-card-heading">
                <h3>Reset password</h3>
                <p>Lost your phone, or an administrator account? Ask an administrator to reset your password
                  (Django admin).</p>
              </div>

              {error && <div className="login-error">{error}</div>}

              <fieldset>
                <label htmlFor="email">Email</label>
                <input type="email" id="email" name="email" placeholder="you@tek-up.de" required value={email}
                  onChange={e => setEmail(e.target.value)} />
              </fieldset>
              <fieldset>
                <label htmlFor="code">6-digit code from the app</label>
                <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={7}
                  placeholder="123456" required value={code} onChange={e => setCode(e.target.value)} />
              </fieldset>
              <fieldset>
                <label htmlFor="password">New password</label>
                <input type="password" id="password" name="password" required minLength={auth.MIN_PASSWORD}
                  value={password} onChange={e => setPassword(e.target.value)} />
              </fieldset>
              <fieldset>
                <label htmlFor="confirm">Confirm new password</label>
                <input type="password" id="confirm" name="confirm" required value={confirm}
                  onChange={e => setConfirm(e.target.value)} />
              </fieldset>
              <fieldset>
                <button type="submit" className="main-button" disabled={busy}>Change password</button>
              </fieldset>
              <p className="signup-line">Remembered it? <Link to="/login">Sign in &rarr;</Link></p>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}
