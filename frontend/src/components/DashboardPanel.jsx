import { useCallback, useEffect, useState } from 'react'
import { Camera, LayoutDashboard, LoaderCircle, MessageSquare, ShieldAlert, Sprout, Store, Tractor } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useT } from '../i18n'
import { routeHref } from '../router'
import ProteinCombobox from './ProteinCombobox'
import { ConversationList, Thread } from './Enquiries'
import { priceText, quantityText } from './ShopPanel'

const UNITS = ['kg', 'g', 'tonne', 'count', 'l']
const EMPTY = { protein_name: '', farm_id: '', quantity_value: '', quantity_unit: 'kg', price_value: '', price_unit: 'kg', harvested_on: '', description: '' }

// Turns the form into the API body. Empty fields become null, and a unit is only sent with its value.
export function listingBody(form) {
  const num = value => (String(value).trim() === '' ? null : Number(value))
  const quantity = num(form.quantity_value)
  const price = num(form.price_value)
  return {
    protein_name: form.protein_name.trim(),
    farm_id: form.farm_id || null,
    quantity_value: quantity,
    quantity_unit: quantity === null ? null : form.quantity_unit,
    price_value: price,
    price_unit: price === null ? null : form.price_unit,
    harvested_on: form.harvested_on || null,
    description: form.description.trim() || null,
  }
}

function Stat({ value, label, tone }) {
  return (
    <div className={`stat-tile ${tone ?? ''}`}>
      <p className="stat-number">{value}</p>
      <p className="stat-label">{label}</p>
    </div>
  )
}

function ListingManager({ farms, onChanged }) {
  const { t, formatNumber, formatCurrency } = useT()
  const { api } = useAuth()
  const [listings, setListings] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [published, setPublished] = useState(false)

  const load = useCallback(async () => {
    try { setListings(await api('GET', 'v1/listings/mine')) } catch (err) { setError(err.message) }
  }, [api])
  useEffect(() => { load() }, [load])

  const set = key => event => setForm(f => ({ ...f, [key]: event.target.value }))

  async function publish(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    setPublished(false)
    try {
      await api('POST', 'v1/listings', listingBody(form))
      setForm(EMPTY)
      setPublished(true)
      await load()
      onChanged?.()
    } catch (err) {
      setError(err.message || t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  async function setStatus(listing, status) {
    try {
      await api('PATCH', `v1/listings/${listing.id}`, { status })
      await load()
      onChanged?.()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="split">
      <div className="card form-card">
        <h2 className="card-title"><Tractor size={22} aria-hidden="true" /> {t('dash.addListing')}</h2>
        <form onSubmit={publish} className="form-card" noValidate>
          <ProteinCombobox label={t('listing.protein')} value={form.protein_name} onChange={v => setForm(f => ({ ...f, protein_name: v }))} />
          <div className="field">
            <label htmlFor="ls-farm">{t('listing.farm')} <span className="optional">({t('common.optional')})</span></label>
            <select id="ls-farm" value={form.farm_id} onChange={set('farm_id')}>
              <option value="">{t('listing.noFarm')}</option>
              {farms.map(f => <option key={f.id} value={f.id}>{f.name}{f.region_name ? ` · ${f.region_name}` : ''}</option>)}
            </select>
          </div>
          <div className="form-row">
            <div className="field"><label htmlFor="ls-qty">{t('listing.quantity')}</label><input id="ls-qty" type="number" min="0" step="any" inputMode="decimal" value={form.quantity_value} onChange={set('quantity_value')} /></div>
            <div className="field"><label htmlFor="ls-qu">{t('farm.unit')}</label>
              <select id="ls-qu" value={form.quantity_unit} onChange={set('quantity_unit')}>{UNITS.map(u => <option key={u} value={u}>{t(`unit.${u}`)}</option>)}</select></div>
          </div>
          <div className="form-row">
            <div className="field"><label htmlFor="ls-price">{t('listing.price')} (KES)</label><input id="ls-price" type="number" min="0" step="any" inputMode="decimal" value={form.price_value} onChange={set('price_value')} aria-describedby="ls-price-help" /></div>
            <div className="field"><label htmlFor="ls-pu">{t('listing.priceFor')}</label>
              <select id="ls-pu" value={form.price_unit} onChange={set('price_unit')}>{UNITS.map(u => <option key={u} value={u}>{t(`unit.${u}`)}</option>)}</select></div>
          </div>
          <p className="hint" id="ls-price-help">{t('listing.priceHelp')}</p>
          <div className="field"><label htmlFor="ls-date">{t('listing.harvested')} <span className="optional">({t('common.optional')})</span></label>
            <input id="ls-date" type="date" max={new Date().toISOString().slice(0, 10)} value={form.harvested_on} onChange={set('harvested_on')} /></div>
          <div className="field"><label htmlFor="ls-desc">{t('listing.description')}</label><textarea id="ls-desc" rows={3} maxLength={2000} value={form.description} onChange={set('description')} /></div>
          {error && <div className="callout callout-error" role="alert"><ShieldAlert size={18} aria-hidden="true" /><p>{error}</p></div>}
          {published && <p className="hint" role="status">{t('listing.published')}</p>}
          <button type="submit" className="btn btn-primary btn-block" disabled={busy || form.protein_name.trim().length < 2}>
            {busy ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : null} {t('listing.submit')}
          </button>
        </form>
      </div>

      <div className="card result-card">
        <h2 className="card-title"><Store size={22} aria-hidden="true" /> {t('dash.listings')}</h2>
        {listings.length === 0 ? <p className="muted">{t('dash.noListings')}</p> : (
          <ul className="farm-list">
            {listings.map(l => (
              <li key={l.id} className="farm-card">
                <div>
                  <h3>{l.title} <span className={`pill ${l.status === 'active' ? '' : 'pill-warn'}`}>{t(`listing.status.${l.status}`)}</span></h3>
                  <p className="hint">{[priceText(l, t, formatCurrency), quantityText(l, t, formatNumber), l.origin.lot_code].filter(Boolean).join(' · ')}</p>
                  <div className="actions">
                    <a className="btn btn-secondary" href={routeHref('shop', l.id)}>{t('listing.view')}</a>
                    {l.status === 'active' && <button type="button" className="btn btn-secondary" onClick={() => setStatus(l, 'sold_out')}>{t('listing.markSoldOut')}</button>}
                    {l.status === 'active' && <button type="button" className="btn btn-secondary" onClick={() => setStatus(l, 'withdrawn')}>{t('listing.withdraw')}</button>}
                    {l.status !== 'active' && <button type="button" className="btn btn-secondary" onClick={() => setStatus(l, 'active')}>{t('listing.reactivate')}</button>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

export default function DashboardPanel() {
  const { t } = useT()
  const { status, user, api } = useAuth()
  const [data, setData] = useState(null)
  const [farms, setFarms] = useState([])
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const isFarmer = user?.role === 'farmer' || user?.role === 'admin'

  const load = useCallback(async () => {
    try {
      setData(await api('GET', 'v1/dashboard'))
      if (isFarmer) setFarms(await api('GET', 'v1/farms'))
    } catch (err) {
      setError(err.message || t('common.error'))
    }
  }, [api, isFarmer, t])

  useEffect(() => { if (status === 'signedIn') load() }, [status, load])

  if (status === 'loading') return <div className="card"><p className="muted">{t('common.loading')}</p></div>
  if (status !== 'signedIn') {
    return (
      <div className="card auth-card">
        <h2 className="card-title"><LayoutDashboard size={22} aria-hidden="true" /> {t('dash.title')}</h2>
        <p>{t('dash.signIn')}</p>
        <a className="btn btn-primary" href={routeHref('account')}>{t('nav.signIn')}</a>
      </div>
    )
  }

  return (
    <div className="dashboard">
      <div className="card dash-head">
        <div>
          <h2 className="card-title"><LayoutDashboard size={22} aria-hidden="true" /> {t('dash.welcome', { name: user.display_name })}</h2>
          <p className="muted">{t(isFarmer ? 'dash.farmerHint' : 'dash.consumerHint')}</p>
        </div>
        <div className="actions">
          <a className="btn btn-secondary" href={routeHref('analyse')}><Camera size={16} aria-hidden="true" /> {t('dash.openAnalyse')}</a>
          <a className="btn btn-secondary" href={routeHref('guide')}><Sprout size={16} aria-hidden="true" /> {t('dash.openGuide')}</a>
          <a className="btn btn-secondary" href={routeHref('shop')}><Store size={16} aria-hidden="true" /> {t('dash.openShop')}</a>
          {isFarmer && <a className="btn btn-secondary" href={routeHref('farm')}><Tractor size={16} aria-hidden="true" /> {t('dash.openFarm')}</a>}
        </div>
      </div>

      {error && <div className="callout callout-error" role="alert"><ShieldAlert size={18} aria-hidden="true" /><p>{error}</p></div>}

      {data && (
        <div className="stat-grid">
          {data.farmer && <Stat value={data.farmer.farms} label={t('dash.statFarms')} />}
          {data.farmer && <Stat value={data.farmer.listings.active} label={t('dash.statListings')} />}
          <Stat value={data.enquiries.total} label={t('dash.statEnquiries')} />
          <Stat value={data.enquiries.awaiting_reply} label={t('dash.statWaiting')} tone={data.enquiries.awaiting_reply ? 'attention' : ''} />
          <Stat value={data.analyses_30d} label={t('dash.statAnalyses')} />
        </div>
      )}

      {isFarmer && <ListingManager farms={farms} onChanged={load} />}

      <div className="card">
        <h2 className="card-title"><MessageSquare size={22} aria-hidden="true" /> {t('dash.conversations')}</h2>
        <ConversationsArea selected={selected} onSelect={setSelected} data={data} reload={load} />
      </div>
    </div>
  )
}

function ConversationsArea({ selected, onSelect, data, reload }) {
  const { t } = useT()
  const { api } = useAuth()
  const [all, setAll] = useState(null)
  const refresh = useCallback(async () => { setAll(await api('GET', 'v1/enquiries')); reload?.() }, [api, reload])
  useEffect(() => { api('GET', 'v1/enquiries').then(setAll).catch(() => setAll([])) }, [api, data?.enquiries.total])
  return (
    <div className="split">
      <ConversationList conversations={all} selectedId={selected} onSelect={onSelect} />
      <div>{selected ? <Thread conversationId={selected} onChanged={refresh} /> : <p className="muted">{t('thread.empty')}</p>}</div>
    </div>
  )
}
