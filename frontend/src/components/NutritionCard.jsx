import { AlertTriangle, Flame, Info, Leaf, LoaderCircle } from 'lucide-react'
import { TrustBadge } from './TrustBadge'
import { useT } from '../i18n'

export function rangeText(range, formatNumber, suffix = '') {
  if (!range) return null
  const { low, high } = range
  return low === high ? `${formatNumber(low)}${suffix}` : `${formatNumber(low)}–${formatNumber(high)}${suffix}`
}

// "Info": how much protein, on what basis, and where the number comes from. An estimate is always labelled as one.
export function NutritionInfo({ data, loading, failed, onRetry }) {
  const { t, formatNumber } = useT()
  const n = data?.nutrition

  return (
    <section className="detail-card" aria-labelledby="info-title">
      <h2 id="info-title" className="detail-title">
        <Flame size={20} aria-hidden="true" /> {t('info.title')}
      </h2>
      {loading && (
        <p className="muted" role="status">
          <LoaderCircle className="spin" size={16} aria-hidden="true" /> {t('info.loading')}
        </p>
      )}
      {failed && (
        <div className="callout callout-warn" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <div>
            <p>{t('info.failed')}</p>
            {onRetry && (
              <button type="button" className="btn btn-secondary" onClick={onRetry}>
                {t('common.retry')}
              </button>
            )}
          </div>
        </div>
      )}
      {n && (
        <>
          <div className="stat-hero">
            <p className="stat-value" aria-label={`${rangeText(n.protein_percent, formatNumber, '%')} ${t('info.proteinLabel')}`}>
              {rangeText(n.protein_percent, formatNumber, '%')}
            </p>
            <p className="stat-caption">
              {t('info.proteinLabel')}
              <span className="muted"> · {t('info.basis', { basis: t(`basis.${n.basis}`) })}</span>
            </p>
            <TrustBadge label={n.provenance} />
          </div>
          <p className="hint">{n.label}</p>
          {n.source?.url && (
            <p className="hint">
              {t('info.sourceFrom')}: <a href={n.source.url} target="_blank" rel="noreferrer noopener">{n.source.title}</a>
            </p>
          )}
          <dl className="mini-stats">
            {[
              ['info.energy', rangeText(n.energy_kcal, formatNumber, ' kcal')],
              ['info.fat', rangeText(n.fat_percent, formatNumber, '%')],
              ['info.carbs', rangeText(n.carbohydrate_percent, formatNumber, '%')],
              ['info.fibre', rangeText(n.fibre_percent, formatNumber, '%')],
            ]
              .filter(([, value]) => value)
              .map(([key, value]) => (
                <div key={key}>
                  <dt>{t(key)}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
          </dl>
          <p className="hint">{t('info.perHundred')}. {t('info.checkBasis')}</p>
          {n.amino_acid_notes && (
            <div>
              <h3 className="small-label">{t('info.aminoTitle')}</h3>
              <p>{n.amino_acid_notes}</p>
            </div>
          )}
          {n.key_nutrients.length > 0 && (
            <div>
              <h3 className="small-label">{t('info.nutrientsTitle')}</h3>
              <ul className="bullets">{n.key_nutrients.map(item => <li key={item}>{item}</li>)}</ul>
            </div>
          )}
          {n.provenance !== 'verified' && n.confidence && <p className="hint"><Info size={13} aria-hidden="true" /> {t('info.confidence', { level: n.confidence })}</p>}
        </>
      )}
    </section>
  )
}

// "Nutritional benefit": plain statements about what the food can contribute, never medical claims.
export function NutritionBenefits({ data }) {
  const { t } = useT()
  const n = data?.nutrition
  if (!n) return null
  return (
    <section className="detail-card" aria-labelledby="benefit-title">
      <h2 id="benefit-title" className="detail-title">
        <Leaf size={20} aria-hidden="true" /> {t('benefit.title')}
      </h2>
      {n.nutritional_benefits.length > 0 ? (
        <ul className="bullets">{n.nutritional_benefits.map(item => <li key={item}>{item}</li>)}</ul>
      ) : (
        <p className="muted">{t('benefit.none')}</p>
      )}
      <div className="hint"><TrustBadge label={n.provenance} /> {t('benefit.note')}</div>
      {n.cautions.length > 0 && (
        <div className="callout callout-warn">
          <AlertTriangle size={18} aria-hidden="true" />
          <div>
            <p><strong>{t('caution.title')}</strong></p>
            <ul className="bullets">{n.cautions.map(item => <li key={item}>{item}</li>)}</ul>
          </div>
        </div>
      )}
    </section>
  )
}
