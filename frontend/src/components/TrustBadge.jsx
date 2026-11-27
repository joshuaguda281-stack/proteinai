import { BadgeCheck, Calculator, Eye, FlaskConical, Info, Sparkles, TriangleAlert, User } from 'lucide-react'
import { useT } from '../i18n'

export const TRUST_LABELS = ['verified', 'image_observation', 'user_submitted', 'computed', 'ai_generated', 'demo']

const ICONS = {
  verified: BadgeCheck,
  image_observation: Eye,
  user_submitted: User,
  computed: Calculator,
  ai_generated: Sparkles,
  demo: FlaskConical,
}

// The label is always words plus an icon, never colour alone.
// `by="other"` is for information someone else entered (a farmer's price), so it never says "you".
export function TrustBadge({ label, by }) {
  const { t } = useT()
  const known = TRUST_LABELS.includes(label) ? label : 'ai_generated'
  const key = known === 'user_submitted' && by === 'other' ? 'user_submitted_other' : known
  const Icon = ICONS[known]
  return (
    <span className={`trust trust-${known}`} title={t(`trust.${key}.help`)}>
      <Icon size={13} aria-hidden="true" />
      {t(`trust.${key}`)}
    </span>
  )
}

const FLAG_KEYS = ['unverified_dose_withheld', 'unstructured_model_output']

// Notices every AI answer carries: raised flags, and whether any sources backed it.
export function EvidenceNotices({ evidence, flags }) {
  const { t } = useT()
  const raised = (flags ?? []).filter(flag => FLAG_KEYS.includes(flag))
  const noSources = evidence && evidence.passages_retrieved === 0
  if (raised.length === 0 && !noSources) return null
  return (
    <div className="notices">
      {raised.map(flag => (
        <div className="callout callout-warn" key={flag} role="status">
          <TriangleAlert size={18} aria-hidden="true" />
          <p>{t(`flag.${flag}`)}</p>
        </div>
      ))}
      {noSources && (
        <div className="callout callout-info">
          <Info size={18} aria-hidden="true" />
          <p>{t('trust.noSources')}</p>
        </div>
      )}
    </div>
  )
}

// A legend and the full list of labelled statements, for people who want to see how an answer was built.
export function ClaimsPanel({ claims }) {
  const { t } = useT()
  if (!Array.isArray(claims) || claims.length === 0) return null
  const present = TRUST_LABELS.filter(label => claims.some(c => c.provenance === label))
  return (
    <details className="claims-panel">
      <summary>
        <strong>{t('trust.title')}</strong> <span className="muted">({t('trust.count', { count: claims.length })})</span>
      </summary>
      <p className="hint">{t('trust.intro')}</p>
      <ul className="legend">
        {present.map(label => (
          <li key={label}>
            <TrustBadge label={label} /> <span className="hint">{t(`trust.${label}.help`)}</span>
          </li>
        ))}
      </ul>
      <ul className="claim-list">
        {claims.map((c, index) => (
          <li key={index}>
            <TrustBadge label={c.provenance} />
            <span>{c.text}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}
