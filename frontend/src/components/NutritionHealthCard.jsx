import { useEffect, useId, useRef, useState } from 'react'
import { Apple, CookingPot, HeartPulse, LoaderCircle, ShieldAlert, Stethoscope } from 'lucide-react'
import { TrustBadge } from './TrustBadge'
import { requestJson } from '../api'
import { basisText, percentRange, profileRequest } from '../profileLogic'

function List({ items }) {
  return <ul className="bullets">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
}

// An optional extra after an identification: protein content, benefits, cooking and when to see a health worker.
// It runs only when asked, because it is a separate AI call. Everything is labelled as an AI estimate, not health advice.
export default function NutritionHealthCard({ ident, fallbackName }) {
  const titleId = useId()
  const request = profileRequest(ident, fallbackName, '')
  const key = request ? `${request.name}|${request.scientific_name ?? ''}` : ''
  const [state, setState] = useState({ key: '', data: null })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const abortRef = useRef(null)
  useEffect(() => () => abortRef.current?.abort(), [])
  useEffect(() => { setError('') }, [key])
  if (!request) return null
  const data = state.key === key ? state.data : null
  const n = data?.nutrition

  async function load() {
    setBusy(true)
    setError('')
    abortRef.current = new AbortController()
    try {
      const body = { name: request.name, ...(request.scientific_name ? { scientific_name: request.scientific_name } : {}) }
      setState({ key, data: await requestJson('POST', 'v1/ai/knowledge/nutrition', body, { signal: abortRef.current.signal }) })
    } catch (err) {
      if (err?.name !== 'AbortError') setError(err.message || 'Could not prepare the nutrition information.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="report-section nutrition-card" aria-labelledby={titleId}>
      <h4 id={titleId}><HeartPulse size={17} aria-hidden="true" /> Nutrition, health and cooking: {request.name}</h4>
      {!n && (
        <>
          <p className="muted">Get the approximate protein content, nutritional benefits, ways to cook it, and when to ask a health worker.</p>
          <button type="button" className="btn btn-secondary" onClick={load} disabled={busy}>
            {busy
              ? <><LoaderCircle className="spin" size={16} aria-hidden="true" /> Preparing nutrition information…</>
              : <><HeartPulse size={16} aria-hidden="true" /> Show nutrition and cooking</>}
          </button>
        </>
      )}
      {error && (
        <div className="callout callout-error" role="alert">
          <ShieldAlert size={18} aria-hidden="true" />
          <p>{error}</p>
        </div>
      )}
      {n && (
        <div aria-live="polite">
          <div className="protein-hero">
            <p className="protein-value">{percentRange(n.protein_percent)}</p>
            <p className="protein-caption">
              protein by {basisText(n.basis)} <TrustBadge label="ai_generated" />
            </p>
            <p className="hint">{n.estimate_label} Confidence: {n.confidence}.</p>
          </div>
          {n.protein_by_form.length > 0 && (
            <table className="table nutrition-table">
              <caption>Approximate protein in common forms</caption>
              <thead><tr><th scope="col">Form</th><th scope="col">Protein</th></tr></thead>
              <tbody>
                {n.protein_by_form.map(f => <tr key={f.form}><th scope="row">{f.form}</th><td>{percentRange(f.protein_percent)}</td></tr>)}
              </tbody>
            </table>
          )}
          <dl className="mini-stats">
            {[['Energy (per 100 g)', n.energy_kcal_per_100g, ' kcal'], ['Fat', n.fat_percent, ''], ['Carbohydrate', n.carbohydrate_percent, ''], ['Fibre', n.fibre_percent, '']]
              .filter(([, v]) => v)
              .map(([label, v, unit]) => (
                <div key={label}><dt>{label}</dt><dd>{unit ? `${v.low === v.high ? v.low : `${v.low}-${v.high}`}${unit}` : percentRange(v)}</dd></div>
              ))}
          </dl>
          {n.protein_quality && <p><strong>Protein quality:</strong> {n.protein_quality}</p>}
          <div className="profile-grid">
            {n.nutritional_benefits.length > 0 && (
              <div className="profile-block"><h5><Apple size={16} aria-hidden="true" /> Nutritional benefits</h5><List items={n.nutritional_benefits} /></div>
            )}
            {n.key_nutrients.length > 0 && <div className="profile-block"><h5>Key nutrients</h5><List items={n.key_nutrients} /></div>}
          </div>
          {n.cooking_methods.length > 0 && (
            <>
              <h5 className="profile-subtitle"><CookingPot size={16} aria-hidden="true" /> Ways to cook it</h5>
              <div className="profile-grid">
                {n.cooking_methods.map(m => (
                  <div key={m.method} className="profile-block">
                    <h5>{m.method}</h5>
                    <p>{m.how}</p>
                    {m.tip && <p className="hint"><strong>Tip:</strong> {m.tip}</p>}
                  </div>
                ))}
              </div>
            </>
          )}
          <div className="profile-grid">
            <div className="profile-block important"><h5><ShieldAlert size={16} aria-hidden="true" /> Prepare it safely</h5><List items={n.preparation_safety} /></div>
            <div className="profile-block important"><h5><ShieldAlert size={16} aria-hidden="true" /> Who should be careful</h5><List items={n.who_should_be_careful} /></div>
          </div>
          <div className="callout callout-lab health-worker">
            <Stethoscope size={20} aria-hidden="true" />
            <div>
              <p><strong>When to ask a health worker</strong></p>
              <List items={n.talk_to_a_health_worker} />
              <p className="hint"><strong>{n.not_medical_advice}</strong></p>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
