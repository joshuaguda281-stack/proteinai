import { useEffect, useRef, useState } from 'react'
import { Camera, FileText, FlaskConical, Layers, LoaderCircle, Microscope, ShieldAlert, Sparkles } from 'lucide-react'
import ProteinCombobox from './ProteinCombobox'
import ImageDropzone from './ImageDropzone'
import ResultReport from './ResultReport'
import { LIMITS, MODES, buildAnalysisForm, postForm, validateAnalysisInput } from '../api'

const MODE_OPTIONS = [
  { id: 'image', label: 'Photo', Icon: Camera, help: 'Upload a photograph of the sample.' },
  { id: 'text', label: 'Description', Icon: FileText, help: 'Describe the sample or your concern in words. No photo needed.' },
  { id: 'both', label: 'Photo + description', Icon: Layers, help: 'Upload a photograph and add what the photo cannot show.' },
]

const EXAMPLES = [
  'Mealworms turned dark in patches after a humid week. About 1 in 20 larvae are affected and they are still moving.',
  'White fuzzy growth appeared on stored groundnuts. The bag was damp and smells musty.',
  'Black soldier fly larvae are slow and pale. Feed is kitchen waste and the bin has been above 35°C.',
]

export default function VisionPanel({ location, setLocation }) {
  const [mode, setMode] = useState('image')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [description, setDescription] = useState('')
  const [protein, setProtein] = useState('')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const resultHeading = useRef(null)
  const abortRef = useRef(null)
  const rule = MODES[mode]

  // Free the preview image and cancel any request still running when the panel closes.
  useEffect(() => () => abortRef.current?.abort(), [])
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  // Move focus to the report when it arrives so keyboard and screen-reader users land on it.
  useEffect(() => {
    if (result) resultHeading.current?.focus()
  }, [result])

  function chooseFile(next) {
    if (!next) return
    const problem = validateAnalysisInput({ mode: 'image', file: next, description: '' })
    if (problem) {
      setError(problem)
      return
    }
    setPreview(URL.createObjectURL(next))
    setFile(next)
    setResult(null)
    setError('')
  }

  function clearFile() {
    setPreview('')
    setFile(null)
    setResult(null)
    setError('')
  }

  function changeMode(next) {
    setMode(next)
    setError('')
  }

  const problem = validateAnalysisInput({ mode, file, description })
  const length = description.length
  const nearLimit = length > LIMITS.description * 0.9

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (problem) {
      setError(problem)
      return
    }
    setBusy(true)
    setError('')
    setResult(null)
    abortRef.current = new AbortController()
    try {
      const body = buildAnalysisForm({ mode, file, description, proteinContext: protein, location })
      const data = await postForm('analyze', body, { signal: abortRef.current.signal })
      setResult(data)
    } catch (err) {
      if (err?.name !== 'AbortError') setError(err.message || 'The analysis failed. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="split">
      <form className="card form-card" onSubmit={submit} noValidate>
        <h2 className="card-title">
          <Microscope size={22} aria-hidden="true" /> Analyse a sample
        </h2>
        <p className="muted">Choose how you want to describe the sample. You can use a photo, words, or both.</p>

        <fieldset className="mode-switch">
          <legend className="visually-hidden">Input type</legend>
          {MODE_OPTIONS.map(({ id, label, Icon }) => (
            <label key={id} className={mode === id ? 'selected' : ''}>
              <input type="radio" name="analysis-mode" value={id} checked={mode === id} onChange={() => changeMode(id)} disabled={busy} />
              <Icon size={18} aria-hidden="true" />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        <p className="hint mode-help">{MODE_OPTIONS.find(o => o.id === mode).help}</p>

        {rule.includesImage && (
          <ImageDropzone file={file} preview={preview} onFile={chooseFile} onClear={clearFile} disabled={busy} />
        )}

        {rule.includesText && (
          <div className="field">
            <label htmlFor="sample-description">
              {mode === 'text' ? 'Describe the sample or your concern' : 'What else should we know?'}
            </label>
            <textarea
              id="sample-description"
              rows={mode === 'text' ? 7 : 4}
              value={description}
              maxLength={LIMITS.description}
              onChange={event => setDescription(event.target.value)}
              aria-describedby="description-hint description-count"
              placeholder={
                mode === 'text'
                  ? 'What does it look like, smell like, how many are affected, what changed recently, and what are the temperature, humidity and feed?'
                  : 'For example: when the change started, how many are affected, smell, temperature, humidity, feed.'
              }
            />
            <div className="field-foot">
              <p className="hint" id="description-hint">
                {mode === 'text'
                  ? 'Without a photo, the report relies entirely on your words. More detail gives a more useful answer.'
                  : 'Your words are reported separately from what is seen in the photo.'}
              </p>
              <p className={`counter ${nearLimit ? 'warn' : ''}`} id="description-count">
                {length} / {LIMITS.description}
              </p>
            </div>
            {mode === 'text' && !description && (
              <div className="examples">
                <span className="small-label">Try an example</span>
                {EXAMPLES.map(text => (
                  <button type="button" key={text} className="chip" onClick={() => setDescription(text)}>
                    <Sparkles size={13} aria-hidden="true" />
                    {text.length > 58 ? `${text.slice(0, 55)}…` : text}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <ProteinCombobox
          label="Protein source"
          optional
          value={protein}
          onChange={setProtein}
          placeholder="Search, or type any protein, e.g. mopane worms"
        />

        <div className="field">
          <label htmlFor="vision-location">
            Location <span className="optional">(optional)</span>
          </label>
          <input
            id="vision-location"
            type="text"
            value={location}
            maxLength={LIMITS.context}
            onChange={event => setLocation(event.target.value)}
            placeholder="e.g. Kisumu, Kenya"
          />
        </div>

        {error && (
          <div className="callout callout-error" role="alert">
            <ShieldAlert size={18} aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}

        <button type="submit" className="btn btn-primary btn-block" disabled={busy || Boolean(problem)} aria-describedby={problem ? 'submit-reason' : undefined}>
          {busy ? (
            <>
              <LoaderCircle className="spin" size={18} aria-hidden="true" /> Analysing…
            </>
          ) : (
            <>
              <Microscope size={18} aria-hidden="true" /> Analyse sample
            </>
          )}
        </button>
        {problem && !busy && (
          <p className="hint center" id="submit-reason">
            {problem}
          </p>
        )}
      </form>

      <div className="card result-card" aria-live="polite" aria-busy={busy}>
        {busy ? (
          <div className="state" role="status">
            <LoaderCircle className="spin" size={34} aria-hidden="true" />
            <h3>Examining your sample</h3>
            <p>This usually takes 10 to 40 seconds. Please keep this page open.</p>
            <div className="skeleton" aria-hidden="true">
              <span /> <span /> <span />
            </div>
          </div>
        ) : result ? (
          <ResultReport result={result} headingRef={resultHeading} location={location} proteinName={protein} />
        ) : (
          <div className="state">
            <FlaskConical size={34} aria-hidden="true" />
            <h3>Your report will appear here</h3>
            <p>It separates what was seen in a photo from what you reported, and explains how sure the analysis is.</p>
            <div className="ghost-report" aria-hidden="true">
              <div className="ghost-identity">
                <span className="ghost-circle" />
                <span className="ghost-lines">
                  <span />
                  <span />
                </span>
                <span className="ghost-bars">
                  <span />
                  <span />
                  <span />
                </span>
              </div>
              <div className="ghost-cols">
                <div>
                  <span className="ghost-label">Seen in the photo</span>
                  <span className="ghost-line" />
                  <span className="ghost-line short" />
                </div>
                <div>
                  <span className="ghost-label">Reported by you</span>
                  <span className="ghost-line" />
                  <span className="ghost-line short" />
                </div>
              </div>
              <div className="ghost-issue">
                <span className="ghost-label">Potential concerns</span>
                <span className="ghost-line" />
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
