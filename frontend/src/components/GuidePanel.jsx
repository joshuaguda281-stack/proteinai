import { useEffect, useRef, useState } from 'react'
import { Leaf, LoaderCircle, ShieldAlert, Sprout } from 'lucide-react'
import ProteinCombobox from './ProteinCombobox'
import ProfileCard from './ProfileCard'
import NutritionHealthCard from './NutritionHealthCard'
import { EvidenceNotices, TrustBadge } from './TrustBadge'
import { LIMITS, postForm } from '../api'

const STAGES = ['Planning', 'Preparation', 'Production', 'Breeding', 'Feeding', 'Harvesting', 'Processing', 'Storage', 'Marketing']

export default function GuidePanel({ location, setLocation }) {
  const [question, setQuestion] = useState('')
  const [proteinType, setProteinType] = useState('Black soldier fly larvae')
  const [stage, setStage] = useState('Production')
  const [guidance, setGuidance] = useState('')
  const [meta, setMeta] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const abortRef = useRef(null)
  const headingRef = useRef(null)

  useEffect(() => () => abortRef.current?.abort(), [])
  useEffect(() => {
    if (guidance) headingRef.current?.focus()
  }, [guidance])

  const tooShort = question.trim().length < 5

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (tooShort) {
      setError('Please enter a more detailed question.')
      return
    }
    setBusy(true)
    setError('')
    setGuidance('')
    setMeta(null)
    abortRef.current = new AbortController()

    const body = new FormData()
    body.append('question', question.trim())
    body.append('protein_type', proteinType.trim())
    body.append('location', location.trim())
    body.append('production_stage', stage)

    try {
      const data = await postForm('farmer-guidance', body, { signal: abortRef.current.signal })
      setGuidance(typeof data.guidance === 'string' ? data.guidance : JSON.stringify(data.guidance ?? data, null, 2))
      setMeta({ evidence: data.evidence, flags: data.flags })
    } catch (err) {
      if (err?.name !== 'AbortError') setError(err.message || 'Could not retrieve farmer guidance.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
    <div className="split">
      <form className="card form-card" onSubmit={submit} noValidate>
        <h2 className="card-title">
          <Sprout size={22} aria-hidden="true" /> Farmer Guide
        </h2>
        <p className="muted">Ask about production, feeding, handling, harvesting, storage or processing.</p>

        <ProteinCombobox label="Protein type" value={proteinType} onChange={setProteinType} />

        <div className="field">
          <label htmlFor="guide-stage">Production stage</label>
          <select id="guide-stage" value={stage} onChange={event => setStage(event.target.value)}>
            {STAGES.map(name => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="guide-location">Location</label>
          <input
            id="guide-location"
            type="text"
            value={location}
            maxLength={LIMITS.context}
            onChange={event => setLocation(event.target.value)}
            placeholder="e.g. Nairobi, Kenya"
          />
        </div>

        <div className="field">
          <label htmlFor="guide-question">Your question</label>
          <textarea
            id="guide-question"
            rows={6}
            value={question}
            maxLength={LIMITS.question}
            onChange={event => setQuestion(event.target.value)}
            placeholder="Example: What temperature and feeding conditions suit black soldier fly larvae?"
          />
        </div>

        {error && (
          <div className="callout callout-error" role="alert">
            <ShieldAlert size={18} aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}

        <button type="submit" className="btn btn-primary btn-block" disabled={busy || tooShort}>
          {busy ? (
            <>
              <LoaderCircle className="spin" size={18} aria-hidden="true" /> Preparing guidance…
            </>
          ) : (
            <>
              <Sprout size={18} aria-hidden="true" /> Get farming guidance
            </>
          )}
        </button>
      </form>

      <div className="card result-card" aria-live="polite" aria-busy={busy}>
        {busy ? (
          <div className="state" role="status">
            <LoaderCircle className="spin" size={34} aria-hidden="true" />
            <h3>Preparing your action plan</h3>
            <p>This usually takes 10 to 30 seconds.</p>
            <div className="skeleton" aria-hidden="true">
              <span /> <span /> <span />
            </div>
          </div>
        ) : guidance ? (
          <article className="report">
            <header className="report-head">
              <h3 ref={headingRef} tabIndex={-1}>
                Your recommendations
              </h3>
            </header>
            <div><TrustBadge label="ai_generated" /></div>
            <pre className="guidance">{guidance}</pre>
            <EvidenceNotices evidence={meta?.evidence} flags={meta?.flags} />
            <footer className="limitations">
              <p>
                <strong>Please note.</strong> This guidance is general and generated by AI. It may not reflect local regulations or
                conditions. Check with an extension officer, veterinarian or food-safety laboratory before acting on anything that
                affects health or safety.
              </p>
            </footer>
          </article>
        ) : (
          <div className="state">
            <Leaf size={34} aria-hidden="true" />
            <h3>Your action plan will appear here</h3>
            <p>Ask a question to receive practical guidance for your protein, stage and location.</p>
          </div>
        )}
      </div>
    </div>
    {/* Varieties, soils and nutrition for the protein chosen above, without needing a question or a photo. */}
    <div className="card learn-card">
      <h2 className="card-title"><Leaf size={22} aria-hidden="true" /> Learn about {proteinType.trim() || 'a protein'}</h2>
      <p className="muted">Choose the protein type above, then open either guide.</p>
      <ProfileCard fallbackName={proteinType} location={location} />
      <NutritionHealthCard fallbackName={proteinType} />
    </div>
    </>
  )
}
