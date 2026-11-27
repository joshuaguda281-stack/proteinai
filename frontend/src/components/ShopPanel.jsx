import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, LoaderCircle, MapPin, Search, ShoppingBasket, Store } from 'lucide-react'
import { requestJson } from '../api'
import { useT } from '../i18n'
import { routeHref } from '../router'
import ListingDetail from './ListingDetail'

const CATEGORIES = ['insect', 'legume', 'plant_protein', 'fungi', 'algae', 'emerging', 'other']

export function priceText(listing, t, formatCurrency) {
  if (!listing.price) return t('shop.priceNone')
  const money = formatCurrency(listing.price.amount, listing.price.currency)
  return listing.price.per ? `${money} ${t('shop.per', { unit: t(`unit.${listing.price.per}`) })}` : money
}

export function quantityText(listing, t, formatNumber) {
  return listing.quantity ? t('shop.available', { quantity: `${formatNumber(listing.quantity.value)} ${t(`unit.${listing.quantity.unit}`)}` }) : null
}

export function ListingCard({ listing }) {
  const { t, formatNumber, formatCurrency } = useT()
  const o = listing.origin
  return (
    <li className="listing-card">
      <a href={routeHref('shop', listing.id)} className="listing-link">
        <span className="listing-cat">{t(`category.${listing.protein.category}`)}</span>
        <h3>{listing.title}</h3>
        {listing.protein.scientific_name && <em className="hint">{listing.protein.scientific_name}</em>}
        <p className="listing-price">{priceText(listing, t, formatCurrency)}</p>
        <p className="hint">{quantityText(listing, t, formatNumber)}</p>
        <p className="listing-origin">
          <MapPin size={14} aria-hidden="true" /> {t('shop.from', { farmer: o.farmer_name })}
          {o.county ? ` · ${t('shop.county', { county: o.county })}` : ''}
        </p>
      </a>
    </li>
  )
}

export default function ShopPanel({ listingId }) {
  const { t } = useT()
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    const params = new URLSearchParams()
    if (q.trim()) params.set('q', q.trim())
    if (category) params.set('category', category)
    try {
      setData(await requestJson('GET', `v1/listings?${params}`))
    } catch (err) {
      setError(err.message || t('shop.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [q, category, t])

  useEffect(() => {
    if (!listingId) load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listingId, category])

  if (listingId) {
    return (
      <div>
        <a className="back-link" href={routeHref('shop')}><ArrowLeft size={16} aria-hidden="true" /> {t('shop.back')}</a>
        <ListingDetail listingId={listingId} />
      </div>
    )
  }

  return (
    <div>
      <div className="card shop-head">
        <h2 className="card-title"><Store size={22} aria-hidden="true" /> {t('shop.title')}</h2>
        <p className="muted">{t('shop.intro')}</p>
        <form className="shop-filters" onSubmit={e => { e.preventDefault(); load() }} role="search">
          <div className="field grow">
            <label htmlFor="shop-q">{t('shop.search')}</label>
            <div className="combobox-control">
              <Search size={17} aria-hidden="true" className="combobox-icon" />
              <input id="shop-q" type="text" value={q} maxLength={100} placeholder={t('shop.searchPlaceholder')} onChange={e => setQ(e.target.value)} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="shop-cat">{t('listing.protein')}</label>
            <select id="shop-cat" value={category} onChange={e => setCategory(e.target.value)}>
              <option value="">{t('shop.allCategories')}</option>
              {CATEGORIES.map(c => <option key={c} value={c}>{t(`category.${c}`)}</option>)}
            </select>
          </div>
          <button type="submit" className="btn btn-primary">{t('shop.search')}</button>
        </form>
      </div>

      {loading && !data && <p className="muted center-text"><LoaderCircle className="spin" size={18} aria-hidden="true" /> {t('common.loading')}</p>}
      {error && <div className="callout callout-error" role="alert"><p>{error}</p></div>}
      {data && data.items.length === 0 && (
        <div className="card state">
          <ShoppingBasket size={34} aria-hidden="true" />
          <h3>{t('shop.empty')}</h3>
          <p>{t('shop.emptyHint')}</p>
          <a className="btn btn-secondary" href={routeHref('dashboard')}>{t('shop.farmerCta')}</a>
        </div>
      )}
      {data && data.items.length > 0 && (
        <>
          <p className="hint" role="status">{t('shop.results', { count: data.total })}</p>
          <ul className="listing-grid">{data.items.map(l => <ListingCard key={l.id} listing={l} />)}</ul>
        </>
      )}
    </div>
  )
}
