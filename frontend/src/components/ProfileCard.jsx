import { useEffect, useId, useRef, useState } from 'react'
import { BookOpen, LoaderCircle, ShieldAlert } from 'lucide-react'
import { TrustBadge } from './TrustBadge'
import { requestJson } from '../api'
import { profileRequest, profileSections, varietyDetails } from '../profileLogic'

// An optional extra under the report. It runs only when the user asks, because it is a separate AI call.
export default function ProfileCard({ ident, fallbackName, location }) {
  const titleId = useId()
  const request = profileRequest(ident, fallbackName, location)
  const key = request ? `${request.name}|${request.location}` : ''
  const [state, setState] = useState({ key: '', data: null })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const abortRef = useRef(null)
  useEffect(() => () => abortRef.current?.abort(), [])
  useEffect(() => { setError('') }, [key])

  if (!request) return null
  const data = state.key === key ? state.data : null

  async function load() {
    setBusy(true)
    setError('')
    abortRef.current = new AbortController()
    try {
      const result = await requestJson('POST', 'v1/ai/knowledge/profile', request, { signal: abortRef.current.signal })
      setState({ key, data: result })
    } catch (err) {
      if (err?.name !== 'AbortError') setError(err.message || 'Could not prepare the field guide.')
    } finally {
      setBusy(false)
    }
  }

  const profile = data?.profile
  return (
    <section className="report-section profile-card" aria-labelledby={titleId}>
      <h4 id={titleId}><BookOpen size={17} aria-hidden="true" /> Field guide: {request.name}</h4>
      {!profile && (
        <>
          <p className="muted">
            Get varieties, where it grows well, soils or growing conditions, recommendations and advice for {request.location || 'your area'}.
          </p>
          <button type="button" className="btn btn-secondary" onClick={load} disabled={busy}>
            {busy ? <><LoaderCircle className="spin" size={16} aria-hidden="true" /> Preparing the field guide…</> : <><BookOpen size={16} aria-hidden="true" /> Show the field guide</>}
          </button>
        </>
      )}
      {error && (
        <div className="callout callout-error" role="alert">
          <ShieldAlert size={18} aria-hidden="true" />
          <p>{error}</p>
        </div>
      )}
      {profile && (
        <div aria-live="polite">
          <TrustBadge label="ai_generated" />
          {profile.overview && <p>{profile.overview}</p>}
          <h5 className="profile-subtitle">Varieties</h5>
          {profile.varieties.length === 0 ? <p className="muted">No well-known named varieties were listed. Ask a local seed or stock supplier.</p> : (
            <ul className="bullets">
              {profile.varieties.map(v => (
                <li key={v.name}>
                  <strong>{v.name}</strong>{v.type ? ` (${v.type})` : ''}{v.notes ? `: ${v.notes}` : ''}
                  {varietyDetails(v).length > 0 && (
                    <ul className="variety-details">{varietyDetails(v).map(d => <li key={d}>{d}</li>)}</ul>
                  )}
                </li>
              ))}
            </ul>
          )}
          <div className="profile-grid">
            {profileSections(profile).map(({ title, items, important }) => (
              <div key={title} className={important ? 'profile-block important' : 'profile-block'}>
                <h5>{important && <ShieldAlert size={16} aria-hidden="true" />} {title}</h5>
                <ul className="bullets">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
              </div>
            ))}
          </div>
          <div className="callout callout-warn">
            <ShieldAlert size={18} aria-hidden="true" />
            <p>
              <strong>General knowledge, not live web data.</strong> This was written by AI from general agricultural knowledge. It has not been
              checked against local sources, and variety names and ranges can be wrong. Confirm with an extension officer, a soil test and a
              licensed seed or stock supplier before you plant or invest.
            </p>
          </div>
        </div>
      )}
    </section>
  )
}
