import { useCallback, useEffect, useState } from 'react'
import { LoaderCircle, MapPin, ShieldAlert, Tractor, Trash2 } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useT } from '../i18n'
import { requestJson } from '../api'
import { routeHref } from '../router'

const EMPTY_FARM = { name: '', region_id: '', area_value: '', area_unit: 'acre', water_source: '', power_source: '', connectivity: '', notes: '' }

// Turns the form into the API body. Empty fields become null so the server stores nothing instead of "".
export function farmBody(form) {
  const text = key => (form[key] ?? '').trim() || null
  const area = String(form.area_value ?? '').trim()
  return {
    name: form.name.trim(),
    region_id: form.region_id || null,
    area_value: area === '' ? null : Number(area),
    area_unit: area === '' ? null : form.area_unit,
    water_source: text('water_source'),
    power_source: text('power_source'),
    connectivity: text('connectivity'),
    notes: text('notes'),
  }
}

export default function FarmPanel() {
  const { t, formatNumber } = useT()
  const { status, user, api } = useAuth()
  const [profile, setProfile] = useState(null)
  const [farms, setFarms] = useState([])
  const [regions, setRegions] = useState([])
  const [units, setUnits] = useState([])
  const [form, setForm] = useState(EMPTY_FARM)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const allowed = status === 'signedIn' && (user?.role === 'farmer' || user?.role === 'admin')

  const load = useCallback(async () => {
    setError('')
    try {
      const [p, f, r, u] = await Promise.all([
        api('GET', 'v1/farmers/me'),
        api('GET', 'v1/farms'),
        requestJson('GET', 'v1/regions?country=KE', undefined, { auth: false }),
        requestJson('GET', 'v1/units?dimension=area', undefined, { auth: false }),
      ])
      setProfile(p)
      setFarms(f)
      setRegions(r)
      setUnits(u)
    } catch (err) {
      setError(err.message || t('common.error'))
    }
  }, [api, t])

  useEffect(() => {
    if (allowed) load()
  }, [allowed, load])

  if (status === 'loading') return <div className="card"><p className="muted">{t('common.loading')}</p></div>

  if (status !== 'signedIn') {
    return (
      <div className="card auth-card">
        <h2 className="card-title"><Tractor size={22} aria-hidden="true" /> {t('farm.title')}</h2>
        <p>{t('farm.signInPrompt')}</p>
        <a className="btn btn-primary" href={routeHref('account')}>{t('nav.signIn')}</a>
      </div>
    )
  }

  if (!allowed) {
    return (
      <div className="card auth-card">
        <h2 className="card-title"><Tractor size={22} aria-hidden="true" /> {t('farm.title')}</h2>
        <p>{t('farm.consumerNotice')}</p>
      </div>
    )
  }

  async function run(action) {
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      await action()
    } catch (err) {
      setError(err.message || t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  const saveProfile = event => {
    event.preventDefault()
    return run(async () => {
      setProfile(await api('PUT', 'v1/farmers/me', { farm_name: profile.farm_name || null, bio: profile.bio || null, public_contact_ok: profile.public_contact_ok }))
      setSaved(true)
    })
  }

  const addFarm = event => {
    event.preventDefault()
    const hasValue = String(form.area_value).trim() !== ''
    if (hasValue && !form.area_unit) {
      setError(t('farm.areaBoth'))
      return
    }
    return run(async () => {
      await api('POST', 'v1/farms', farmBody(form))
      setForm(EMPTY_FARM)
      setFarms(await api('GET', 'v1/farms'))
    })
  }

  const removeFarm = farm => {
    if (!window.confirm(t('farm.deleteConfirm', { name: farm.name }))) return
    return run(async () => {
      await api('DELETE', `v1/farms/${farm.id}`)
      setFarms(await api('GET', 'v1/farms'))
    })
  }

  const set = key => event => setForm(f => ({ ...f, [key]: event.target.value }))

  return (
    <div className="split">
      <div className="card form-card">
        <h2 className="card-title"><Tractor size={22} aria-hidden="true" /> {t('farm.profile')}</h2>
        {!profile ? (
          <p className="muted"><LoaderCircle className="spin" size={16} aria-hidden="true" /> {t('common.loading')}</p>
        ) : (
          <form onSubmit={saveProfile} className="form-card" noValidate>
            <div className="field">
              <label htmlFor="fp-name">{t('farm.profileName')}</label>
              <input id="fp-name" type="text" maxLength={160} value={profile.farm_name ?? ''} onChange={e => setProfile(p => ({ ...p, farm_name: e.target.value }))} />
            </div>
            <div className="field">
              <label htmlFor="fp-bio">{t('farm.bio')}</label>
              <textarea id="fp-bio" rows={3} maxLength={2000} value={profile.bio ?? ''} onChange={e => setProfile(p => ({ ...p, bio: e.target.value }))} />
            </div>
            <label className="checkbox-field">
              <input type="checkbox" checked={Boolean(profile.public_contact_ok)} onChange={e => setProfile(p => ({ ...p, public_contact_ok: e.target.checked }))} aria-describedby="fp-contact-hint" />
              <span>{t('farm.contactOk')}</span>
            </label>
            <p className="hint" id="fp-contact-hint">{t('farm.contactHint')}</p>
            <p className="hint">{t('farm.verified', { status: profile.verified_status })}</p>
            <button type="submit" className="btn btn-secondary" disabled={busy}>{t('farm.saveProfile')}</button>
            {saved && <p className="hint" role="status">{t('farm.saved')}</p>}
          </form>
        )}

        <h3 className="subhead">{t('farm.add')}</h3>
        <form onSubmit={addFarm} className="form-card" noValidate>
          <div className="field">
            <label htmlFor="fm-name">{t('farm.name')}</label>
            <input id="fm-name" type="text" maxLength={160} value={form.name} onChange={set('name')} required />
          </div>
          <div className="field">
            <label htmlFor="fm-county">{t('farm.county')} <span className="optional">({t('common.optional')})</span></label>
            <select id="fm-county" value={form.region_id} onChange={set('region_id')}>
              <option value="">{t('farm.chooseCounty')}</option>
              {regions.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </div>
          <div className="form-row">
            <div className="field">
              <label htmlFor="fm-area">{t('farm.area')}</label>
              <input id="fm-area" type="number" min="0" step="any" inputMode="decimal" placeholder={t('farm.areaExample')} value={form.area_value} onChange={set('area_value')} />
            </div>
            <div className="field">
              <label htmlFor="fm-unit">{t('farm.unit')}</label>
              <select id="fm-unit" value={form.area_unit} onChange={set('area_unit')}>
                {units.length === 0 ? <option value="acre">acre</option> : units.map(u => <option key={u.code} value={u.code}>{u.name}</option>)}
              </select>
            </div>
          </div>
          <div className="field"><label htmlFor="fm-water">{t('farm.water')}</label><input id="fm-water" type="text" maxLength={120} value={form.water_source} onChange={set('water_source')} /></div>
          <div className="field"><label htmlFor="fm-power">{t('farm.power')}</label><input id="fm-power" type="text" maxLength={120} value={form.power_source} onChange={set('power_source')} /></div>
          <div className="field"><label htmlFor="fm-conn">{t('farm.connectivity')}</label><input id="fm-conn" type="text" maxLength={120} value={form.connectivity} onChange={set('connectivity')} /></div>
          <div className="field"><label htmlFor="fm-notes">{t('farm.notes')}</label><textarea id="fm-notes" rows={2} maxLength={2000} value={form.notes} onChange={set('notes')} /></div>
          <button type="submit" className="btn btn-primary btn-block" disabled={busy || !form.name.trim()}>
            {busy ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : null} {t('farm.addButton')}
          </button>
        </form>
        {error && (
          <div className="callout callout-error" role="alert">
            <ShieldAlert size={18} aria-hidden="true" />
            <p>{error}</p>
          </div>
        )}
      </div>

      <div className="card result-card">
        <h2 className="card-title"><MapPin size={22} aria-hidden="true" /> {t('farm.farms')}</h2>
        {farms.length === 0 ? (
          <div className="state">
            <Tractor size={34} aria-hidden="true" />
            <p>{t('farm.none')}</p>
          </div>
        ) : (
          <ul className="farm-list">
            {farms.map(farm => (
              <li key={farm.id} className="farm-card">
                <div>
                  <h3>{farm.name}</h3>
                  <p className="hint">
                    {[farm.region_name, farm.area_value != null ? `${formatNumber(farm.area_value)} ${t(`unit.${farm.area_unit}`)}` : null, farm.water_source].filter(Boolean).join(' · ')}
                  </p>
                  {farm.notes && <p>{farm.notes}</p>}
                </div>
                <button type="button" className="icon-btn" onClick={() => removeFarm(farm)} disabled={busy} aria-label={`${t('farm.delete')} ${farm.name}`}>
                  <Trash2 size={17} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="hint">{t('farm.planHint')}</p>
      </div>
    </div>
  )
}
