
import { useEffect, useRef, useState } from 'react'
import {
  Activity,
  Camera,
  CheckCircle2,
  FileImage,
  FlaskConical,
  Leaf,
  LoaderCircle,
  MapPin,
  Microscope,
  ShieldAlert,
  Sprout,
  UploadCloud,
  X,
  ArrowRight
} from 'lucide-react'

// API requests automatically use the forwarded application URL.
// Example: /ports/8010/api/analyze-image
const API_ROOT = new URL('./api/', window.location.href)

function apiUrl(endpoint) {
  return new URL(endpoint, API_ROOT).toString()
}

const styles = `
* {
  box-sizing: border-box;
}

body {
  margin: 0;
  font-family: Inter, system-ui, Arial, sans-serif;
  background: #f3f6f3;
  color: #183329;
}

button, input, select, textarea {
  font: inherit;
}

button {
  cursor: pointer;
}

.app {
  min-height: 100vh;
}

.header {
  background: #10291f;
  color: white;
  padding: 17px 5%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 15px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-icon {
  background: #b7e4c7;
  color: #10291f;
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 12px;
}

.brand h2 {
  margin: 0;
  font-size: 21px;
}

.brand small {
  color: #b7c9bd;
  letter-spacing: 1.5px;
}

.header-status {
  font-size: 13px;
  color: #c9dfd1;
}

.status {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.dot {
  width: 8px;
  height: 8px;
  background: #55bd78;
  border-radius: 50%;
}

.container {
  max-width: 1120px;
  margin: auto;
  padding: 35px 22px;
}

.hero {
  margin-bottom: 27px;
}

.eyebrow {
  color: #37845c;
  font-weight: 800;
  font-size: 11px;
  letter-spacing: 2px;
}

.hero h1 {
  font-size: clamp(29px, 5vw, 43px);
  margin: 10px 0;
  line-height: 1.2;
}

.hero h1 span {
  color: #37845c;
}

.hero p {
  color: #64756c;
  line-height: 1.7;
  max-width: 700px;
}

.tabs {
  display: flex;
  gap: 10px;
  margin: 25px 0;
  flex-wrap: wrap;
}

.tab {
  border: 1px solid #d9e4dc;
  padding: 12px 20px;
  border-radius: 10px;
  background: white;
  color: #365547;
  font-weight: 700;
  display: flex;
  align-items: center;
  gap: 8px;
}

.tab.active {
  background: #173d2c;
  color: white;
  border-color: #173d2c;
}

.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  align-items: start;
}

.panel {
  background: white;
  border: 1px solid #e1e9e3;
  border-radius: 15px;
  padding: 23px;
  box-shadow: 0 5px 20px rgba(20,50,35,.035);
  min-width: 0;
}

.panel h2 {
  font-size: 19px;
  margin: 0 0 8px;
  display: flex;
  align-items: center;
  gap: 9px;
}

.muted {
  color: #718078;
  font-size: 13px;
  line-height: 1.6;
}

.field {
  margin: 19px 0;
}

.field label {
  display: block;
  font-weight: 700;
  font-size: 13px;
  margin-bottom: 8px;
}

.field input,
.field select,
.field textarea {
  width: 100%;
  border: 1px solid #d8e2da;
  border-radius: 9px;
  padding: 12px;
  background: #fbfdfb;
  color: #183329;
  outline: none;
}

.field input:focus,
.field select:focus,
.field textarea:focus {
  border-color: #37845c;
}

.field textarea {
  min-height: 125px;
  resize: vertical;
}

.upload {
  border: 2px dashed #c8d9cc;
  border-radius: 12px;
  padding: 28px 15px;
  text-align: center;
  background: #f8fbf8;
  cursor: pointer;
  transition: .2s ease;
}

.upload:hover {
  border-color: #37845c;
  background: #f0f8f1;
}

.upload img {
  max-width: 100%;
  max-height: 260px;
  border-radius: 9px;
  object-fit: contain;
}

.upload p {
  margin: 10px 0;
}

.upload-icon {
  color: #37845c;
}

.primary {
  border: 0;
  background: #246b46;
  color: white;
  padding: 13px 19px;
  border-radius: 9px;
  font-weight: 750;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
}

.primary:hover {
  background: #194f34;
}

.primary:disabled {
  opacity: .55;
  cursor: not-allowed;
}

.secondary {
  background: #edf4ee;
  border: 1px solid #d8e4da;
  padding: 8px 12px;
  border-radius: 8px;
  color: #315d43;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.notice {
  padding: 13px;
  border-radius: 9px;
  margin: 15px 0;
  font-size: 13px;
  line-height: 1.6;
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.error {
  background: #fff0ed;
  color: #a43829;
  border: 1px solid #f4c9c2;
}

.success {
  background: #edf8ef;
  color: #28623b;
  border: 1px solid #cce6d1;
}

.file-notice {
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
}

.result {
  margin-top: 20px;
}

.result h3 {
  font-size: 16px;
  margin: 20px 0 8px;
  color: #246b46;
}

.result pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  background: #f5f8f5;
  padding: 15px;
  border-radius: 9px;
  font-size: 12px;
  line-height: 1.65;
  color: #294638;
  overflow-x: auto;
}

.result p {
  line-height: 1.65;
  color: #4f6257;
}

.report-section {
  border-top: 1px solid #e7eee8;
  padding-top: 14px;
  margin-top: 18px;
}

.report-section h4 {
  color: #246b46;
  font-size: 12px;
  letter-spacing: .7px;
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 10px;
}

.report-section ul {
  padding-left: 20px;
  margin: 8px 0;
}

.report-section li {
  color: #4f6257;
  font-size: 13px;
  line-height: 1.7;
  margin-bottom: 5px;
}

.identified {
  background: #edf8ef;
  border: 1px solid #d2e8d6;
  padding: 15px;
  border-radius: 10px;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}

.identified h3 {
  margin: 4px 0;
  color: #194f34;
}

.identified p {
  margin: 4px 0;
  font-size: 12px;
}

.identified small {
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 1px;
  color: #37845c;
}

.identified-icon {
  background: white;
  padding: 10px;
  border-radius: 9px;
  color: #246b46;
}

.confidence {
  font-size: 11px;
  padding: 6px 9px;
  background: white;
  border-radius: 20px;
  margin-left: auto;
  color: #28623b;
}

.issue-card {
  background: #fffaf1;
  border: 1px solid #f1dfbd;
  border-radius: 9px;
  padding: 13px;
  margin: 10px 0;
}

.issue-top {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 13px;
}

.issue-card p {
  font-size: 13px;
}

.severity {
  font-size: 11px;
  font-weight: 800;
  color: #98601c;
}

.action {
  font-size: 12px;
  line-height: 1.6;
  color: #315d43;
}

.no-issues {
  background: #edf8ef;
  color: #28623b;
  padding: 12px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
}

.lab-note {
  background: #f1f5fa;
  border: 1px solid #dbe5f0;
  border-radius: 9px;
  padding: 13px;
  display: flex;
  gap: 10px;
  margin-top: 17px;
  color: #31516e;
}

.lab-note p {
  font-size: 13px;
  margin-bottom: 0;
}

.limitations {
  font-size: 12px;
  color: #718078;
}

.footer {
  text-align: center;
  padding: 30px 15px;
  color: #829087;
  font-size: 12px;
  line-height: 1.6;
}

.empty-state {
  text-align: center;
  padding: 35px 15px;
  color: #718078;
}

.empty-state svg {
  color: #37845c;
}

.empty-state h3 {
  color: #315d43;
}

.empty-state p {
  font-size: 13px;
  line-height: 1.7;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

@media(max-width: 720px) {
  .grid {
    grid-template-columns: 1fr;
  }

  .container {
    padding: 25px 15px;
  }

  .panel {
    padding: 18px;
  }
}
`

function App() {
  const [tab, setTab] = useState('vision')

  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState('')
  const [proteinContext, setProteinContext] = useState('')
  const [location, setLocation] = useState('Kenya')
  const [analysis, setAnalysis] = useState(null)

  const [question, setQuestion] = useState('')
  const [proteinType, setProteinType] = useState('Black soldier fly larvae')
  const [stage, setStage] = useState('Production')
  const [guidance, setGuidance] = useState('')

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [apiStatus, setApiStatus] = useState('Checking connection...')

  const fileInput = useRef(null)

  // Check whether the FastAPI backend is reachable.
  useEffect(() => {
    let active = true

    fetch(apiUrl('health'))
      .then(async response => {
        if (!response.ok) {
          throw new Error('API unavailable')
        }
        return response.json()
      })
      .then(data => {
        if (active) {
          setApiStatus(
            data.status === 'ok'
              ? 'Backend connected'
              : 'Check backend'
          )
        }
      })
      .catch(() => {
        if (active) {
          setApiStatus('Backend connection unavailable')
        }
      })

    return () => {
      active = false
    }
  }, [])

  // Release preview image memory when the component is removed.
  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview)
      }
    }
  }, [preview])

  function chooseFile(next) {
    if (!next) return

    if (!next.type.startsWith('image/')) {
      setError('Please select a valid image.')
      return
    }

    if (next.size > 8 * 1024 * 1024) {
      setError('Your image must be smaller than 8 MB.')
      return
    }

    setPreview(current => {
      if (current) URL.revokeObjectURL(current)
      return URL.createObjectURL(next)
    })

    setFile(next)
    setAnalysis(null)
    setError('')
  }

  function clearImage() {
    if (preview) {
      URL.revokeObjectURL(preview)
    }

    setPreview('')
    setFile(null)
    setAnalysis(null)
    setError('')

    if (fileInput.current) {
      fileInput.current.value = ''
    }
  }

  async function readResponse(response) {
    const responseText = await response.text()

    let data

    try {
      data = JSON.parse(responseText)
    } catch {
      throw new Error(
        `Unexpected server response (HTTP ${response.status}). Check the API URL and backend.`
      )
    }

    if (!response.ok) {
      const detail = data.detail || data.message || data

      throw new Error(
        typeof detail === 'string'
          ? detail
          : JSON.stringify(detail)
      )
    }

    return data
  }

  async function analyzeImage() {
    if (!file) {
      setError('Please upload a protein sample image first.')
      return
    }

    setBusy(true)
    setError('')
    setAnalysis(null)

    const body = new FormData()

    body.append('image', file)
    body.append('protein_context', proteinContext)
    body.append('location_context', location)

    try {
      const response = await fetch(apiUrl('analyze-image'), {
        method: 'POST',
        body
      })

      const data = await readResponse(response)

      setAnalysis(data.analysis ?? data)
    } catch (err) {
      setError(err.message || 'Image analysis failed.')
    } finally {
      setBusy(false)
    }
  }

  async function askGuide(event) {
    event.preventDefault()

    if (question.trim().length < 5) {
      setError('Please enter a more detailed question.')
      return
    }

    setBusy(true)
    setError('')
    setGuidance('')

    const body = new FormData()

    body.append('question', question)
    body.append('protein_type', proteinType)
    body.append('location', location)
    body.append('production_stage', stage)

    try {
      const response = await fetch(apiUrl('farmer-guidance'), {
        method: 'POST',
        body
      })

      const data = await readResponse(response)

      setGuidance(
        typeof data.guidance === 'string'
          ? data.guidance
          : JSON.stringify(data.guidance ?? data, null, 2)
      )
    } catch (err) {
      setError(err.message || 'Could not retrieve farmer guidance.')
    } finally {
      setBusy(false)
    }
  }

  function renderList(items) {
    if (!Array.isArray(items) || items.length === 0) {
      return <p className="muted">No information provided.</p>
    }

    return (
      <ul>
        {items.map((item, index) => (
          <li key={index}>
            {typeof item === 'string'
              ? item
              : JSON.stringify(item)}
          </li>
        ))}
      </ul>
    )
  }

  function renderAnalysis() {
    if (!analysis) return null

    if (typeof analysis === 'string') {
      return <pre>{analysis}</pre>
    }

    // Some backend responses may wrap the AI result.
    const report = analysis

    const identification = report.identification || {}
    const issues = Array.isArray(report.potential_issues)
      ? report.potential_issues
      : []

    return (
      <div className="result">
        <h3>AI analysis results</h3>

        <div className="identified">
          <div className="identified-icon">
            <Leaf size={21} />
          </div>

          <div>
            <small>LIKELY IDENTIFICATION</small>

            <h3>
              {identification.common_name ||
                report.common_name ||
                report.identification ||
                'Identification uncertain'}
            </h3>

            <p>
              {identification.scientific_name ||
                report.scientific_name ||
                'Scientific name not established'}
              {' · '}
              {identification.protein_category ||
                report.protein_category ||
                'Category not specified'}
            </p>
          </div>

          <span className="confidence">
            {identification.confidence ||
              report.confidence ||
              'Unclear'} confidence
          </span>
        </div>

        {identification.reasoning && (
          <div className="report-section">
            <h4>IDENTIFICATION REASONING</h4>
            <p>{identification.reasoning}</p>
          </div>
        )}

        <div className="report-section">
          <h4>
            <Activity size={16} />
            VISIBLE OBSERVATIONS
          </h4>
          {renderList(report.visible_observations)}
        </div>

        <div className="report-section">
          <h4>
            <ShieldAlert size={16} />
            POTENTIAL QUALITY CONCERNS
          </h4>

          {issues.length > 0 ? (
            issues.map((item, index) => (
              <div className="issue-card" key={index}>
                <div className="issue-top">
                  <b>{item.issue || 'Potential concern'}</b>
                  <span className="severity">
                    {item.concern_level || 'Unclear'}
                  </span>
                </div>

                <p>
                  {item.visual_evidence ||
                    item.evidence ||
                    'No additional visual evidence provided.'}
                </p>

                {Array.isArray(item.possible_explanations) &&
                  item.possible_explanations.length > 0 && (
                    <p>
                      <b>Possible explanations:</b>{' '}
                      {item.possible_explanations.join('; ')}
                    </p>
                  )}

                {item.recommended_action && (
                  <div className="action">
                    <b>Suggested action:</b>{' '}
                    {item.recommended_action}
                  </div>
                )}
              </div>
            ))
          ) : (
            <div className="no-issues">
              <CheckCircle2 size={17} />
              No clear abnormality was identified in the visible
              sample. This does not prove it is safe or disease-free.
            </div>
          )}
        </div>

        <div className="report-section">
          <h4>
            <ArrowRight size={16} />
            IMMEDIATE ACTIONS
          </h4>
          {renderList(report.immediate_actions)}
        </div>

        <div className="report-section">
          <h4>
            <Sprout size={16} />
            PREVENTION AND GOOD PRACTICE
          </h4>
          {renderList(report.prevention_and_good_practice)}
        </div>

        <div className="lab-note">
          <FlaskConical size={19} />

          <div>
            <b>Expert / laboratory confirmation</b>

            <p>
              {report.expert_or_lab_confirmation ||
                'Seek qualified expert or laboratory assessment where disease or contamination is suspected.'}
            </p>
          </div>
        </div>

        <div className="notice success">
          <ShieldAlert size={17} />

          <span>
            {report.limitations ||
              'Visual screening is preliminary. A photograph alone cannot confirm a disease, pathogen, or food safety. Laboratory or expert confirmation may be necessary.'}
          </span>
        </div>

        <div className="report-section">
          <h4>FULL TECHNICAL RESPONSE</h4>
          <details>
            <summary className="muted">
              View complete AI response
            </summary>
            <pre>{JSON.stringify(report, null, 2)}</pre>
          </details>
        </div>
      </div>
    )
  }

  return (
    <div className="app">
      <style>{styles}</style>

      <header className="header">
        <div className="brand">
          <div className="brand-icon">
            <Leaf size={25} />
          </div>

          <div>
            <h2>ProteinAI</h2>
            <small>INTELLIGENCE FOR AFRICA</small>
          </div>
        </div>

        <div className="header-status status">
          <span className="dot" />
          {apiStatus}
        </div>
      </header>

      <main className="container">
        <section className="hero">
          <div className="eyebrow">
            ALTERNATIVE PROTEIN INTELLIGENCE
          </div>

          <h1>
            Understand your <span>protein.</span>
            <br />
            Improve your production.
          </h1>

          <p>
            An AI-powered platform for identifying alternative
            protein sources, screening visible quality concerns,
            and supporting better production decisions across Africa.
          </p>
        </section>

        <div className="tabs">
          <button
            className={`tab ${tab === 'vision' ? 'active' : ''}`}
            onClick={() => {
              setTab('vision')
              setError('')
            }}
          >
            <Camera size={16} />
            ProteinAI Vision
          </button>

          <button
            className={`tab ${tab === 'guide' ? 'active' : ''}`}
            onClick={() => {
              setTab('guide')
              setError('')
            }}
          >
            <Sprout size={16} />
            Farmer Guide
          </button>
        </div>

        {error && (
          <div className="notice error">
            <ShieldAlert size={17} />
            <span>{error}</span>
          </div>
        )}

        {tab === 'vision' ? (
          <div className="grid">
            <section className="panel">
              <h2>
                <FileImage size={19} />
                Upload a protein sample
              </h2>

              <p className="muted">
                Upload a clear photograph of an alternative protein
                source. Maximum file size: 8 MB.
              </p>

              <div
                className="upload"
                onClick={() => fileInput.current?.click()}
                onDragOver={event => event.preventDefault()}
                onDrop={event => {
                  event.preventDefault()
                  chooseFile(event.dataTransfer.files?.[0])
                }}
              >
                {preview ? (
                  <img
                    src={preview}
                    alt="Uploaded protein sample"
                  />
                ) : (
                  <>
                    <div className="upload-icon">
                      <UploadCloud size={38} />
                    </div>

                    <p>
                      <strong>Choose or drop an image here</strong>
                    </p>

                    <p className="muted">
                      JPEG, PNG, WEBP and other image formats
                    </p>
                  </>
                )}
              </div>

              <input
                ref={fileInput}
                type="file"
                accept="image/jpeg,image/png,image/webp,image/gif"
                hidden
                onChange={event =>
                  chooseFile(event.target.files?.[0])
                }
              />

              {file && (
                <div className="notice success file-notice">
                  <span className="status">
                    <CheckCircle2 size={16} />
                    {file.name}
                  </span>

                  <button
                    type="button"
                    className="secondary"
                    onClick={clearImage}
                  >
                    <X size={14} />
                    Remove
                  </button>
                </div>
              )}

              <div className="field">
                <label>Protein source (optional)</label>

                <input
                  value={proteinContext}
                  onChange={event =>
                    setProteinContext(event.target.value)
                  }
                  placeholder="e.g. Soybeans, mushrooms, insect larvae"
                />
              </div>

              <div className="field">
                <label>Location</label>

                <input
                  value={location}
                  onChange={event =>
                    setLocation(event.target.value)
                  }
                  placeholder="e.g. Kisumu, Kenya"
                />
              </div>

              <button
                className="primary"
                disabled={busy || !file}
                onClick={analyzeImage}
              >
                {busy ? (
                  <>
                    <LoaderCircle className="spin" size={18} />
                    Analysing sample...
                  </>
                ) : (
                  <>
                    <Microscope size={18} />
                    Analyse sample
                  </>
                )}
              </button>
            </section>

            <section className="panel">
              <h2>
                <Activity size={19} />
                Analysis report
              </h2>

              <p className="muted">
                Protein identification, visible observations,
                potential quality concerns and recommended actions.
              </p>

              {!analysis && !busy && (
                <div className="empty-state">
                  <FlaskConical size={35} />

                  <h3>Your report will appear here</h3>

                  <p>
                    Upload a protein sample to begin. ProteinAI will
                    examine visible features and identify possible
                    quality concerns.
                  </p>
                </div>
              )}

              {busy && (
                <div className="empty-state">
                  <LoaderCircle className="spin" size={35} />

                  <h3>ProteinAI is examining your sample</h3>

                  <p>
                    Please wait while the AI processes your image.
                  </p>
                </div>
              )}

              {analysis && renderAnalysis()}
            </section>
          </div>
        ) : (
          <div className="grid">
            <section className="panel">
              <h2>
                <Sprout size={20} />
                Farmer Guide
              </h2>

              <p className="muted">
                Ask questions about alternative-protein production,
                nutrition, handling, harvesting and storage.
              </p>

              <form onSubmit={askGuide}>
                <div className="field">
                  <label>Protein type</label>

                  <select
                    value={proteinType}
                    onChange={event =>
                      setProteinType(event.target.value)
                    }
                  >
                    <option>Black soldier fly larvae</option>
                    <option>Soybeans</option>
                    <option>Edible mushrooms</option>
                    <option>Spirulina and microalgae</option>
                    <option>Crickets</option>
                    <option>Peas and legumes</option>
                    <option>Other alternative proteins</option>
                  </select>
                </div>

                <div className="field">
                  <label>Production stage</label>

                  <select
                    value={stage}
                    onChange={event =>
                      setStage(event.target.value)
                    }
                  >
                    <option>Planning</option>
                    <option>Preparation</option>
                    <option>Production</option>
                    <option>Breeding</option>
                    <option>Feeding</option>
                    <option>Harvesting</option>
                    <option>Processing</option>
                    <option>Storage</option>
                    <option>Marketing</option>
                  </select>
                </div>

                <div className="field">
                  <label>Location</label>

                  <input
                    value={location}
                    onChange={event =>
                      setLocation(event.target.value)
                    }
                    placeholder="e.g. Nairobi, Kenya"
                  />
                </div>

                <div className="field">
                  <label>Your question</label>

                  <textarea
                    value={question}
                    onChange={event =>
                      setQuestion(event.target.value)
                    }
                    placeholder="Example: What temperature and feeding conditions are suitable for raising black soldier fly larvae?"
                    required
                  />
                </div>

                <button
                  className="primary"
                  type="submit"
                  disabled={busy || question.trim().length < 5}
                >
                  {busy ? (
                    <>
                      <LoaderCircle className="spin" size={18} />
                      Preparing guidance...
                    </>
                  ) : (
                    <>
                      <Sprout size={18} />
                      Get farming guidance
                    </>
                  )}
                </button>
              </form>
            </section>

            <section className="panel">
              <h2>
                <FlaskConical size={20} />
                Your recommendations
              </h2>

              <p className="muted">
                Practical guidance based on your selected protein,
                production stage and location.
              </p>

              {guidance ? (
                <div className="result">
                  <h3>ProteinAI recommendations</h3>
                  <pre>{guidance}</pre>
                </div>
              ) : (
                <div className="empty-state">
                  <Leaf size={35} />

                  <h3>Your action plan will appear here</h3>

                  <p>
                    Submit a question to receive practical,
                    context-aware farming guidance.
                  </p>
                </div>
              )}
            </section>
          </div>
        )}

        <div className="footer">
          <MapPin size={14} />
          {' '}Built for alternative protein innovation in Africa.
          <br />
          <br />
          ProteinAI · Hack the Fork 2026
        </div>
      </main>
    </div>
  )
}

export default App
