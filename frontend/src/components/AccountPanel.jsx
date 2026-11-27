import { useState } from 'react'
import { Eye, EyeOff, KeyRound, LoaderCircle, LogOut, ShieldAlert, Tractor } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useT } from '../i18n'
import { routeHref } from '../router'

const MIN_PASSWORD = 10

export default function AccountPanel({ onDone }) {
  const { t } = useT()
  const { status, user, signIn, register, signOut } = useAuth()
  const [mode, setMode] = useState('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState('farmer')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      if (mode === 'signin') await signIn(email.trim(), password)
      else await register({ email: email.trim(), password, display_name: name.trim(), role, preferred_language: 'en', country_code: 'KE' })
      setPassword('')
      onDone?.(mode === 'register' ? role : null)
    } catch (err) {
      setError(err.message || t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  if (status === 'loading') {
    return (
      <div className="card auth-card">
        <p className="muted">
          <LoaderCircle className="spin" size={16} aria-hidden="true" /> {t('account.loading')}
        </p>
      </div>
    )
  }

  if (status === 'signedIn' && user) {
    return (
      <div className="card auth-card">
        <h2 className="card-title">
          <KeyRound size={22} aria-hidden="true" /> {t('account.title')}
        </h2>
        <p>{t('account.signedInAs', { name: user.display_name })}</p>
        <dl className="facts">
          <div>
            <dt>{t('account.email')}</dt>
            <dd>{user.email}</dd>
          </div>
          <div>
            <dt>{t('account.roleLabel')}</dt>
            <dd>{t(`account.role.${user.role === 'farmer' || user.role === 'consumer' ? user.role : 'consumer'}`)}</dd>
          </div>
        </dl>
        <div className="actions">
          {(user.role === 'farmer' || user.role === 'admin') && (
            <a className="btn btn-secondary" href={routeHref('farm')}>
              <Tractor size={17} aria-hidden="true" /> {t('account.goToFarm')}
            </a>
          )}
          <button type="button" className="btn btn-secondary" onClick={signOut}>
            <LogOut size={17} aria-hidden="true" /> {t('account.signOut')}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="card auth-card">
      <h2 className="card-title">
        <KeyRound size={22} aria-hidden="true" /> {t('account.title')}
      </h2>
      <p className="muted">{t('account.intro')}</p>

      <div className="segmented" role="tablist" aria-label={t('account.title')}>
        {['signin', 'register'].map(id => (
          <button key={id} type="button" role="tab" aria-selected={mode === id} className={mode === id ? 'selected' : ''} onClick={() => { setMode(id); setError('') }}>
            {t(id === 'signin' ? 'account.signInTab' : 'account.createTab')}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="form-card" noValidate>
        {mode === 'register' && (
          <div className="field">
            <label htmlFor="acc-name">{t('account.name')}</label>
            <input id="acc-name" type="text" autoComplete="name" value={name} maxLength={120} onChange={e => setName(e.target.value)} required />
          </div>
        )}
        <div className="field">
          <label htmlFor="acc-email">{t('account.email')}</label>
          <input id="acc-email" type="text" inputMode="email" autoComplete="email" autoCapitalize="none" value={email} maxLength={254} onChange={e => setEmail(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="acc-password">{t('account.password')}</label>
          <div className="password-row">
            <input
              id="acc-password"
              type={show ? 'text' : 'password'}
              autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
              value={password}
              maxLength={128}
              onChange={e => setPassword(e.target.value)}
              aria-describedby={mode === 'register' ? 'acc-password-hint' : undefined}
              required
            />
            <button type="button" className="icon-btn" onClick={() => setShow(s => !s)} aria-label={t(show ? 'account.hidePassword' : 'account.showPassword')}>
              {show ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
            </button>
          </div>
          {mode === 'register' && (
            <p className="hint" id="acc-password-hint">
              {t('account.passwordHint', { min: MIN_PASSWORD })}
            </p>
          )}
        </div>
        {mode === 'register' && (
          <fieldset className="role-choice">
            <legend>{t('account.role')}</legend>
            {['farmer', 'consumer'].map(id => (
              <label key={id} className={role === id ? 'selected' : ''}>
                <input type="radio" name="acc-role" value={id} checked={role === id} onChange={() => setRole(id)} />
                {t(`account.role.${id}`)}
              </label>
            ))}
          </fieldset>
        )}

        {error && (
          <div className="callout callout-error" role="alert">
            <ShieldAlert size={18} aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}

        <button type="submit" className="btn btn-primary btn-block" disabled={busy || !email || !password || (mode === 'register' && !name.trim())}>
          {busy ? (
            <>
              <LoaderCircle className="spin" size={18} aria-hidden="true" /> {t('account.working')}
            </>
          ) : (
            t(mode === 'signin' ? 'account.submitSignIn' : 'account.submitCreate')
          )}
        </button>
      </form>
    </div>
  )
}
