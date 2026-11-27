import { useCallback, useEffect, useState } from 'react'
import { LoaderCircle, MapPin, MessageSquare, Send, ShieldAlert } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { requestJson } from '../api'
import { useT } from '../i18n'
import { routeHref } from '../router'
import { TrustBadge } from './TrustBadge'
import { NutritionBenefits, NutritionInfo } from './NutritionCard'
import RecipeCard from './RecipeCard'
import { Thread } from './Enquiries'
import { priceText, quantityText } from './ShopPanel'

const MAX = 1000

// "Connect direct to farmer": a message through the platform. Contact details stay private unless the farmer shares them.
function Connect({ listing }) {
  const { t } = useT()
  const { status, api } = useAuth()
  const [conversationId, setConversationId] = useState(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (status !== 'signedIn' || listing.is_mine) return
    api('GET', 'v1/enquiries').then(list => setConversationId(list.find(c => c.listing.id === listing.id)?.id ?? null)).catch(() => {})
  }, [status, listing.id, listing.is_mine, api])

  async function send(event) {
    event.preventDefault()
    if (!text.trim() || busy) return
    setBusy(true)
    setError('')
    try {
      const created = await api('POST', `v1/listings/${listing.id}/enquiries`, { message: text.trim() })
      setConversationId(created.id)
      setText('')
    } catch (err) {
      setError(err.message || t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="detail-card" aria-labelledby="connect-title">
      <h2 id="connect-title" className="detail-title"><MessageSquare size={20} aria-hidden="true" /> {t('connect.title')}</h2>
      {listing.contact && <p className="callout callout-info">{t('connect.shared', { email: listing.contact.email })}</p>}
      {listing.is_mine ? (
        <p className="muted">{t('connect.own')}</p>
      ) : status !== 'signedIn' ? (
        <>
          <p>{t('connect.intro')}</p>
          <a className="btn btn-primary" href={routeHref('account')}>{t('connect.signIn')}</a>
        </>
      ) : conversationId ? (
        <Thread conversationId={conversationId} />
      ) : (
        <form onSubmit={send} className="form-card" noValidate>
          <p className="muted">{t('connect.intro')}</p>
          <div className="field">
            <label htmlFor="enquiry-text">{t('connect.message')}</label>
            <textarea id="enquiry-text" rows={4} maxLength={MAX} value={text} placeholder={t('connect.placeholder')} onChange={e => setText(e.target.value)} />
            <p className="counter">{t('connect.counter', { count: text.length, max: MAX })}</p>
          </div>
          {error && <div className="callout callout-error" role="alert"><ShieldAlert size={18} aria-hidden="true" /><p>{error}</p></div>}
          <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
            {busy ? <><LoaderCircle className="spin" size={18} aria-hidden="true" /> {t('connect.sending')}</> : <><Send size={16} aria-hidden="true" /> {t('connect.send')}</>}
          </button>
        </form>
      )}
    </section>
  )
}

// "Source: from the farmer": who grew it, where, and which lot it is.
export function SourceCard({ listing }) {
  const { t, formatDate } = useT()
  const o = listing.origin
  const fmt = value => (value ? formatDate(value, { dateStyle: 'medium' }) : null)
  const rows = [
    ['source.farmer', o.farmer_name],
    ['source.farm', o.farm_name],
    ['source.county', o.county],
    ['source.lot', o.lot_code],
    ['source.harvested', fmt(o.harvested_on)],
    ['source.listed', fmt(o.listed_on)],
    ['source.verification', t(`source.${o.farmer_verified_status}`)],
  ].filter(([, value]) => value)
  return (
    <section className="detail-card" aria-labelledby="source-title">
      <h2 id="source-title" className="detail-title"><MapPin size={20} aria-hidden="true" /> {t('source.title')}</h2>
      <dl className="facts">{rows.map(([key, value]) => <div key={key}><dt>{t(key)}</dt><dd>{value}</dd></div>)}</dl>
      <p className="hint">{t('source.lotHelp')}</p>
    </section>
  )
}

export default function ListingDetail({ listingId }) {
  const { t, formatNumber, formatCurrency } = useT()
  const { status } = useAuth()
  const [listing, setListing] = useState(null)
  const [error, setError] = useState('')
  const [nutrition, setNutrition] = useState(null)
  const [nutritionState, setNutritionState] = useState('idle') // idle | loading | failed | done

  useEffect(() => {
    let active = true
    setListing(null)
    setError('')
    setNutrition(null)
    setNutritionState('idle')
    requestJson('GET', `v1/listings/${listingId}`).then(l => active && setListing(l)).catch(err => active && setError(err.status === 404 ? t('shop.notFound') : err.message))
    return () => { active = false }
  }, [listingId, status, t])

  const loadNutrition = useCallback(async slug => {
    setNutritionState('loading')
    try {
      // A stored answer comes back instantly. Only the first visitor to a new protein triggers the AI.
      let data = await requestJson('GET', `v1/proteins/${slug}/nutrition`)
      if (!data.nutrition) data = await requestJson('POST', 'v1/ai/consumer/nutrition', { protein_slug: slug })
      setNutrition(data)
      setNutritionState('done')
    } catch {
      setNutritionState('failed')
    }
  }, [])

  useEffect(() => {
    if (listing) loadNutrition(listing.protein.slug)
  }, [listing?.protein.slug, loadNutrition]) // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <div className="callout callout-error" role="alert"><p>{error}</p></div>
  if (!listing) return <p className="muted"><LoaderCircle className="spin" size={16} aria-hidden="true" /> {t('common.loading')}</p>

  return (
    <div className="detail">
      <header className="detail-head">
        <p className="listing-cat">{t(`category.${listing.protein.category}`)}</p>
        <h1>{listing.title}</h1>
        {listing.protein.scientific_name && <p><em>{listing.protein.scientific_name}</em></p>}
        <p className="listing-price">
          {priceText(listing, t, formatCurrency)} {listing.price && <TrustBadge label="user_submitted" by="other" />}
        </p>
        {listing.price && <p className="hint">{t('source.priceNote')}</p>}
        <p className="hint">{quantityText(listing, t, formatNumber)}{listing.status === 'sold_out' ? ` · ${t('shop.soldOut')}` : ''}</p>
        {listing.description && <p>{listing.description}</p>}
      </header>
      <div className="detail-grid">
        <SourceCard listing={listing} />
        <NutritionInfo data={nutrition} loading={nutritionState === 'loading'} failed={nutritionState === 'failed'} onRetry={() => loadNutrition(listing.protein.slug)} />
        <NutritionBenefits data={nutrition} />
        <RecipeCard proteinSlug={listing.protein.slug} />
        <Connect listing={listing} />
      </div>
    </div>
  )
}
