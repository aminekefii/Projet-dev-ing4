import { useEffect, useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { auth, type AuthenticatorSetup as Setup } from '../../api'
import { homeFor } from '../../auth/homeFor'
import { useAuth } from '../../auth/useAuth'
import { usePageTitle } from '../../hooks/usePageTitle'

/** After sign-up (or a first sign-in): scan the QR code, then type the 6-digit code to finish. */
export default function AuthenticatorSetup() {
  usePageTitle('Set Up Your Authenticator — TEK-UP Certified Students')
  const { user, ready, confirmSetup } = useAuth()
  const navigate = useNavigate()
  const fromState = (useLocation().state as { setup?: Setup } | null)?.setup ?? null
  const [setup, setSetup] = useState<Setup | null>(fromState)
  const [missing, setMissing] = useState(false)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  // Page refreshed or opened directly: ask Django for the setup still pending in this browser.
  useEffect(() => {
    if (setup) return
    let alive = true
    auth.pendingSetup()
      .then(s => { if (!alive) return; if (s) setSetup(s); else setMissing(true) })
      .catch(() => { if (alive) setMissing(true) })
    return () => { alive = false }
  }, [setup])

  if (ready && user) return <Navigate to={homeFor(user.role)} replace />
  if (missing) return <Navigate to="/login" replace />

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const u = await confirmSetup(code)
      navigate(homeFor(u.role), { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'That code is not correct. Check the app and try again.')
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
              <h6>One last step</h6>
              <h2>Secure your account with an <em>authenticator</em> <span>app</span></h2>
              <p>The app gives you a 6-digit code that changes every 30 seconds. You need it now to finish, and later
                if you forget your password.</p>
              <ol className="authenticator-steps">
                <li>Install <strong>Google Authenticator</strong> or <strong>Microsoft Authenticator</strong> on your phone.</li>
                <li>In the app, tap <strong>+</strong>, then scan the QR code.</li>
                <li>Type the 6-digit code the app shows.</li>
              </ol>
            </div>
          </div>

          <div className="col-lg-6">
            <form className="login-card" onSubmit={onSubmit}>
              <div className="login-card-heading">
                <h3>Scan this code</h3>
                {setup && <p>Account: {setup.email}</p>}
              </div>

              {error && <div className="login-error">{error}</div>}

              {setup ? (
                <>
                  <div className="authenticator-qr">
                    <img src={setup.qrSvg} alt="QR code to scan with your authenticator app" width={200} height={200} />
                  </div>
                  <p className="authenticator-key">Can&rsquo;t scan? Enter this key in the app:
                    <code>{setup.secret}</code></p>
                  <fieldset>
                    <label htmlFor="code">6-digit code</label>
                    <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={7}
                      placeholder="123456" required value={code} onChange={e => setCode(e.target.value)} />
                  </fieldset>
                  <fieldset>
                    <button type="submit" className="main-button" disabled={busy}>Finish</button>
                  </fieldset>
                </>
              ) : (
                <p>Loading&hellip;</p>
              )}
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}
