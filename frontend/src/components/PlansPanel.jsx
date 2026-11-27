import { useCallback, useEffect, useState } from 'react'
import { ClipboardList, LoaderCircle, Plus, ShieldAlert, Sparkles, Trash2, X } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useT } from '../i18n'
import { requestJson } from '../api'
import { routeHref } from '../router'
import { TrustBadge } from './TrustBadge'
import {
  EMPTY_ENTERPRISE, MAX_ENTERPRISES, aiPlanBody, assumptionsBody, assumptionsToForm, kes, planBody, rowsFromSuggestions, validatePlanForm,
} from '../plansLogic'

const EMPTY_FORM = {
  name: '', farm_id: '', total_area_value: '', area_unit: 'acre', reserve_percent: '10',
  goals: '', water: '', labour: '', budget: '', enterprises: [{ ...EMPTY_ENTERPRISE }, { ...EMPTY_ENTERPRISE }],
}
const YIELD_UNITS = ['kg', 'g', 'tonne', 'l', 'piece']

function Error_({ message }) {
  if (!message) return null
  return (
    <div className="callout callout-error" role="alert">
      <ShieldAlert size={18} aria-hidden="true" />
      <p>{message}</p>
    </div>
  )
}

function Money({ minor }) {
  const { formatCurrency } = useT()
  const value = kes(minor)
  return value === null ? <span className="muted">not available</span> : <span>{formatCurrency(value)}</span>
}

function NewPlan({ api, farms, units, onSaved, onCancel }) {
  const { formatNumber } = useT()
  const [form, setForm] = useState(EMPTY_FORM)
  const [preview, setPreview] = useState(null)
  const [suggestions, setSuggestions] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const set = (key, value) => setForm(f => ({ ...f, [key]: value }))
  const setRow = (index, key, value) => setForm(f => ({ ...f, enterprises: f.enterprises.map((r, i) => (i === index ? { ...r, [key]: value } : r)) }))
  const farm = farms.find(f => f.id === form.farm_id)

  async function run(kind, action) {
    setBusy(kind)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(err.message || 'Something went wrong.')
    } finally {
      setBusy('')
    }
  }
  const invalid = validatePlanForm({ ...form, name: form.name || 'x' })
  const body = () => {
    const b = planBody(form)
    if (farm && !b.total_area_value && farm.area_value) {
      b.total_area_value = farm.area_value
      b.area_unit = farm.area_unit
    }
    return b
  }
  const showPreview = () =>
    run('preview', async () => {
      const { name, farm_id, goals, water, labour, budget, ...rest } = body()
      void name; void farm_id; void goals; void water; void labour; void budget
      setPreview(await api('POST', 'v1/farm-plans/allocate', { ...rest, area_unit: rest.area_unit ?? 'acre' }))
    })
  const askAi = () =>
    run('ai', async () => {
      const data = await api('POST', 'v1/ai/farmer/plan', aiPlanBody(form))
      setSuggestions(data)
      setForm(f => ({ ...f, enterprises: rowsFromSuggestions(data.enterprises) }))
      setPreview(null)
    })
  const save = event => {
    event.preventDefault()
    const problem = validatePlanForm(form)
    if (problem) return setError(problem)
    return run('save', async () => onSaved(await api('POST', 'v1/farm-plans', body())))
  }

  return (
    <form className="card form-card" onSubmit={save} noValidate>
      <h2 className="card-title"><ClipboardList size={22} aria-hidden="true" /> New farm plan</h2>
      <p className="muted">Divide your land between enterprises. The areas are calculated from your priorities. The AI only suggests priorities and notes.</p>
      <div className="field">
        <label htmlFor="plan-name">Plan name</label>
        <input id="plan-name" value={form.name} maxLength={160} onChange={e => set('name', e.target.value)} placeholder="e.g. Long rains 2025" />
      </div>
      {farms.length > 0 && (
        <div className="field">
          <label htmlFor="plan-farm">Farm</label>
          <select id="plan-farm" value={form.farm_id} onChange={e => set('farm_id', e.target.value)}>
            <option value="">Not linked to a farm</option>
            {farms.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </div>
      )}
      <div className="field">
        <label htmlFor="plan-area">Total area{farm?.area_value ? ` (leave empty to use ${farm.area_value} ${farm.area_unit})` : ''}</label>
        <div className="row">
          <input id="plan-area" type="number" min="0" step="any" value={form.total_area_value} onChange={e => set('total_area_value', e.target.value)} />
          <select aria-label="Area unit" value={form.area_unit} onChange={e => set('area_unit', e.target.value)}>
            {(units.length ? units.map(u => u.code) : ['acre', 'hectare', 'm2']).map(code => <option key={code}>{code}</option>)}
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="plan-reserve">Reserve for paths, water, buildings and buffers (percent)</label>
        <input id="plan-reserve" type="number" min="0" max="59" step="any" value={form.reserve_percent} onChange={e => set('reserve_percent', e.target.value)} />
      </div>
      <fieldset className="field">
        <legend className="field-label">Enterprises and priority (a higher number gets more land)</legend>
        {form.enterprises.map((row, index) => (
          <div className="row" key={index}>
            <input aria-label={`Enterprise ${index + 1} name`} value={row.name} maxLength={160} onChange={e => setRow(index, 'name', e.target.value)} placeholder="e.g. Tilapia" />
            <input aria-label={`Enterprise ${index + 1} priority`} type="number" min="0" step="any" value={row.weight} onChange={e => setRow(index, 'weight', e.target.value)} />
            <button type="button" className="btn btn-secondary" aria-label={`Remove enterprise ${index + 1}`}
              disabled={form.enterprises.length <= 1} onClick={() => set('enterprises', form.enterprises.filter((_, i) => i !== index))}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        ))}
        <button type="button" className="btn btn-secondary" disabled={form.enterprises.length >= MAX_ENTERPRISES}
          onClick={() => set('enterprises', [...form.enterprises, { ...EMPTY_ENTERPRISE }])}>
          <Plus size={16} aria-hidden="true" /> Add enterprise
        </button>
      </fieldset>
      {['goals', 'water', 'labour', 'budget'].map(key => (
        <div className="field" key={key}>
          <label htmlFor={`plan-${key}`}>{key[0].toUpperCase() + key.slice(1)} (optional)</label>
          <input id={`plan-${key}`} value={form[key]} maxLength={key === 'goals' ? 1000 : 300} onChange={e => set(key, e.target.value)} />
        </div>
      ))}
      <Error_ message={error} />
      {preview && (
        <div className="callout callout-info">
          <div>
            <TrustBadge label="computed" />
            <ul>
              {preview.plots.map(p => <li key={p.name}>{p.name}: {formatNumber(p.area)} {preview.unit} ({p.share_percent}%)</li>)}
              <li>Reserve: {formatNumber(preview.reserve)} {preview.unit}</li>
            </ul>
          </div>
        </div>
      )}
      {suggestions && (
        <div className="callout callout-info">
          <div>
            <TrustBadge label="ai_generated" />
            {suggestions.notes?.overall_note && <p>{suggestions.notes.overall_note}</p>}
            {suggestions.enterprises.map(e => (
              <details key={e.name}>
                <summary>{e.name} (priority {e.priority})</summary>
                {e.why && <p>{e.why}</p>}
                {[['Consider', e.considerations], ['Check first', e.things_to_check], ['Risks', e.risks]].map(([title, items]) =>
                  items?.length ? <div key={title}><strong>{title}</strong><ul>{items.map(i => <li key={i}>{i}</li>)}</ul></div> : null)}
              </details>
            ))}
            <p className="muted">AI suggestions are a starting point. Check them with an extension officer.</p>
          </div>
        </div>
      )}
      <div className="row">
        <button type="button" className="btn btn-secondary" disabled={!!busy || !!invalid} onClick={showPreview}>
          {busy === 'preview' ? <LoaderCircle className="spin" size={16} aria-hidden="true" /> : null} Show areas
        </button>
        <button type="button" className="btn btn-secondary" disabled={!!busy || !!(invalid && !farm)} onClick={askAi}>
          {busy === 'ai' ? <LoaderCircle className="spin" size={16} aria-hidden="true" /> : <Sparkles size={16} aria-hidden="true" />} Suggest priorities with AI
        </button>
      </div>
      <div className="row">
        <button type="submit" className="btn btn-primary" disabled={!!busy}>
          {busy === 'save' ? <LoaderCircle className="spin" size={16} aria-hidden="true" /> : null} Save plan
        </button>
        <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

function CostEditor({ allocation, units, onSave, busy }) {
  const [form, setForm] = useState(() => assumptionsToForm(allocation.assumptions))
  const setLine = (index, key, value) => setForm(f => ({ ...f, cost_lines: f.cost_lines.map((l, i) => (i === index ? { ...l, [key]: value } : l)) }))
  return (
    <form onSubmit={event => { event.preventDefault(); onSave(assumptionsBody(form)) }}>
      <p className="muted">Your own figures, in Kenyan shillings. <TrustBadge label="user_submitted" /></p>
      {form.cost_lines.map((line, index) => (
        <div className="row" key={index}>
          <input aria-label="Cost category" value={line.category} placeholder="e.g. Feed" onChange={e => setLine(index, 'category', e.target.value)} />
          <input aria-label="Amount in KES" type="number" min="0" step="any" value={line.amount} onChange={e => setLine(index, 'amount', e.target.value)} />
          <select aria-label="Cost basis" value={line.basis} onChange={e => setLine(index, 'basis', e.target.value)}>
            <option value="total">for the whole plot</option>
            <option value="per_area">per {allocation.unit}</option>
          </select>
          <button type="button" className="btn btn-secondary" aria-label="Remove cost" onClick={() => setForm(f => ({ ...f, cost_lines: f.cost_lines.filter((_, i) => i !== index) }))}>
            <Trash2 size={16} aria-hidden="true" />
          </button>
        </div>
      ))}
      <button type="button" className="btn btn-secondary" disabled={form.cost_lines.length >= 30}
        onClick={() => setForm(f => ({ ...f, cost_lines: [...f.cost_lines, { category: '', description: '', amount: '', basis: 'total' }] }))}>
        <Plus size={16} aria-hidden="true" /> Add cost
      </button>
      <div className="row">
        <div className="field">
          <label>Expected yield per {allocation.unit}</label>
          <input type="number" min="0" step="any" value={form.yield_per_area} onChange={e => setForm(f => ({ ...f, yield_per_area: e.target.value }))} />
        </div>
        <div className="field">
          <label>Yield unit</label>
          <select value={form.yield_unit} onChange={e => setForm(f => ({ ...f, yield_unit: e.target.value }))}>
            {(units.length ? units : YIELD_UNITS).map(u => <option key={u}>{u}</option>)}
          </select>
        </div>
        <div className="field">
          <label>Price per yield unit (KES)</label>
          <input type="number" min="0" step="any" value={form.price} onChange={e => setForm(f => ({ ...f, price: e.target.value }))} />
        </div>
      </div>
      <button type="submit" className="btn btn-primary" disabled={busy}>Save figures</button>
    </form>
  )
}

function Results({ summary }) {
  const { formatNumber } = useT()
  if (!summary) return null
  return (
    <div>
      <TrustBadge label="computed" />
      <dl className="stats">
        <dt>Total cost</dt><dd><Money minor={summary.total_cost_minor} /></dd>
        <dt>Cost per area unit</dt><dd><Money minor={summary.cost_per_area_minor} /></dd>
        <dt>Break-even price per yield unit</dt><dd><Money minor={summary.break_even_price_minor} /></dd>
        <dt>Revenue</dt><dd><Money minor={summary.revenue_minor} /></dd>
        <dt>Margin</dt><dd><Money minor={summary.margin_minor} />{summary.margin_percent !== null && ` (${summary.margin_percent}%)`}</dd>
        {summary.total_yield !== null && <><dt>Total yield</dt><dd>{formatNumber(summary.total_yield)}</dd></>}
      </dl>
      {summary.sensitivity && (
        <table className="table">
          <caption>Margin if price (rows) and yield (columns) change by these percentages</caption>
          <thead>
            <tr><th scope="col">Price \ Yield</th>{summary.sensitivity_yield_steps.map(y => <th scope="col" key={y}>{y > 0 ? `+${y}` : y}%</th>)}</tr>
          </thead>
          <tbody>
            {summary.sensitivity.map(row => (
              <tr key={row.price_change_percent}>
                <th scope="row">{row.price_change_percent > 0 ? `+${row.price_change_percent}` : row.price_change_percent}%</th>
                {row.margins_minor.map((m, i) => <td key={i}><Money minor={m} /></td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function PlanDetail({ api, planId, onDeleted }) {
  const { formatNumber } = useT()
  const [plan, setPlan] = useState(null)
  const [explanation, setExplanation] = useState(null)
  const [units, setUnits] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    Promise.all([api('GET', `v1/farm-plans/${planId}`), requestJson('GET', 'v1/units', undefined, { auth: false })])
      .then(([p, u]) => {
        if (!live) return
        setPlan(p)
        setUnits(u.filter(x => ['mass', 'count', 'volume'].includes(x.dimension)).map(x => x.code))
      })
      .catch(err => live && setError(err.message))
    return () => { live = false }
  }, [api, planId])

  async function run(action) {
    setBusy(true)
    setError('')
    try { await action() } catch (err) { setError(err.message || 'Something went wrong.') } finally { setBusy(false) }
  }
  const saveAssumptions = (allocation, body) =>
    run(async () => {
      setPlan(await api('PUT', `v1/farm-plans/${planId}/allocations/${allocation.id}/assumptions`, body))
      setExplanation(null)
    })
  const explain = () => run(async () => setExplanation((await api('POST', 'v1/ai/farmer/cost', { plan_id: planId })).explanation))
  const remove = () => {
    if (!window.confirm(`Delete the plan "${plan.name}"?`)) return
    return run(async () => { await api('DELETE', `v1/farm-plans/${planId}`); onDeleted() })
  }

  if (!plan) return <div className="card">{error ? <Error_ message={error} /> : <p className="muted">Loading…</p>}</div>
  return (
    <div className="card">
      <h2 className="card-title"><ClipboardList size={22} aria-hidden="true" /> {plan.name}</h2>
      <p className="muted">
        {formatNumber(plan.total_area)} {plan.unit}{plan.farm ? ` on ${plan.farm.name}` : ''}, reserve {plan.reserve_percent}%. <TrustBadge label="computed" />
      </p>
      <Error_ message={error} />
      {plan.allocations.map(a => (
        <section key={a.id} className="plan-row">
          <h3>{a.label}: {formatNumber(a.area)} {a.unit} ({a.share_percent}%)</h3>
          {a.kind === 'enterprise' ? (
            <>
              {a.ai_notes?.why && <p><TrustBadge label="ai_generated" /> {a.ai_notes.why}</p>}
              <details>
                <summary>Costs, yield and price</summary>
                <CostEditor allocation={a} units={units} busy={busy} onSave={body => saveAssumptions(a, body)} />
              </details>
              <Results summary={a.summary} />
            </>
          ) : null}
        </section>
      ))}
      <section>
        <h3>All enterprises</h3>
        <dl className="stats">
          <dt>Total cost</dt><dd><Money minor={plan.totals.total_cost_minor} /></dd>
          <dt>Revenue</dt><dd><Money minor={plan.totals.revenue_minor} /></dd>
          <dt>Margin</dt><dd><Money minor={plan.totals.margin_minor} /></dd>
        </dl>
        {!plan.totals.complete && <p className="muted">Revenue and margin appear once every enterprise has a yield and a price.</p>}
      </section>
      <div className="row">
        <button className="btn btn-secondary" disabled={busy} onClick={explain}><Sparkles size={16} aria-hidden="true" /> Explain these costs with AI</button>
        <button className="btn btn-secondary" disabled={busy} onClick={remove}><Trash2 size={16} aria-hidden="true" /> Delete plan</button>
      </div>
      {explanation && (
        <div className="callout callout-info">
          <div>
            <TrustBadge label="ai_generated" />
            <p>{explanation.summary}</p>
            {[['Main cost drivers', 'main_cost_drivers'], ['Ways to improve', 'ways_to_improve'], ['Figures to check', 'assumptions_to_check'], ['Warnings', 'warnings']].map(([title, key]) =>
              explanation[key]?.length ? <div key={key}><strong>{title}</strong><ul>{explanation[key].map(i => <li key={i}>{i}</li>)}</ul></div> : null)}
          </div>
        </div>
      )}
      <p><a href={routeHref('plans')}>Back to all plans</a></p>
    </div>
  )
}

export default function PlansPanel({ planId }) {
  const { t, formatNumber } = useT()
  const { status, user, api } = useAuth()
  const [plans, setPlans] = useState([])
  const [farms, setFarms] = useState([])
  const [units, setUnits] = useState([])
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const allowed = status === 'signedIn' && (user?.role === 'farmer' || user?.role === 'admin')

  const load = useCallback(async () => {
    setError('')
    try {
      const [p, f, u] = await Promise.all([api('GET', 'v1/farm-plans'), api('GET', 'v1/farms'), requestJson('GET', 'v1/units?dimension=area', undefined, { auth: false })])
      setPlans(p)
      setFarms(f)
      setUnits(u)
    } catch (err) {
      setError(err.message || t('common.error'))
    }
  }, [api, t])
  useEffect(() => { if (allowed && !planId) load() }, [allowed, planId, load])

  if (status === 'loading') return <div className="card"><p className="muted">{t('common.loading')}</p></div>
  if (!allowed) {
    return (
      <div className="card auth-card">
        <h2 className="card-title"><ClipboardList size={22} aria-hidden="true" /> Farm plans</h2>
        <p>{status === 'signedIn' ? 'Farm plans are for farmer accounts.' : 'Sign in with a farmer account to plan how to use your land.'}</p>
        {status !== 'signedIn' && <a className="btn btn-primary" href={routeHref('account')}>{t('nav.signIn')}</a>}
      </div>
    )
  }
  if (planId) return <PlanDetail api={api} planId={planId} onDeleted={() => { window.location.hash = routeHref('plans') }} />
  if (creating) {
    return <NewPlan api={api} farms={farms} units={units} onCancel={() => setCreating(false)} onSaved={plan => { window.location.hash = routeHref('plans', plan.id) }} />
  }
  return (
    <div className="card">
      <h2 className="card-title"><ClipboardList size={22} aria-hidden="true" /> Farm plans</h2>
      <p className="muted">Split your land between enterprises, enter your costs, and see the likely margin.</p>
      <Error_ message={error} />
      {plans.length === 0 ? <p>You have no plans yet.</p> : (
        <ul className="plain-list">
          {plans.map(p => (
            <li key={p.id}>
              <a href={routeHref('plans', p.id)}>{p.name}</a>: {formatNumber(p.total_area)} {p.unit}, {p.enterprises} enterprise{p.enterprises === 1 ? '' : 's'}
            </li>
          ))}
        </ul>
      )}
      <button className="btn btn-primary" onClick={() => setCreating(true)}><Plus size={16} aria-hidden="true" /> New plan</button>
    </div>
  )
}
