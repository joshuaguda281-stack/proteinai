import { ClaimsPanel, EvidenceNotices } from './TrustBadge'
import ProfileCard from './ProfileCard'
import NutritionHealthCard from './NutritionHealthCard'
import { keyPoints, sortIssues } from '../reportLogic'
import {
  Activity,
  CircleAlert,
  ClipboardList,
  FileText,
  FlaskConical,
  Image as ImageIcon,
  Info,
  Leaf,
  Lightbulb,
  ShieldAlert,
  Sprout,
  TriangleAlert,
  CheckCircle2,
} from 'lucide-react'

const CONFIDENCE_SCORE = { Low: 1, Medium: 2, High: 3 }

const MODE_BASIS = {
  image_only: {
    label: 'Photo analysed',
    Icon: ImageIcon,
    text: 'This report is based on the photograph you uploaded. It describes what is visible and does not confirm a diagnosis.',
  },
  text_only: {
    label: 'Description only, no image examined',
    Icon: FileText,
    text: 'No image was examined. Everything below comes from your written description, so nothing has been visually confirmed.',
  },
  image_and_text: {
    label: 'Photo and your description',
    Icon: ImageIcon,
    text: 'This report uses your photograph and your written description. What the photo shows and what you reported are kept separate.',
  },
}

const CONCERN_ICON = { Low: Info, Moderate: TriangleAlert, High: ShieldAlert, Unclear: CircleAlert }

export function ConfidenceMeter({ level, label = 'Confidence' }) {
  const score = CONFIDENCE_SCORE[level] ?? 1
  return (
    <div className="confidence" role="img" aria-label={`${label}: ${level} (${score} of 3)`}>
      <div className="confidence-bars" aria-hidden="true">
        {[1, 2, 3].map(n => (
          <span key={n} className={n <= score ? `on level-${score}` : ''} />
        ))}
      </div>
      <span className="confidence-text" aria-hidden="true">
        {level} {label.toLowerCase()}
      </span>
    </div>
  )
}

function BulletList({ items, empty }) {
  if (!items || items.length === 0) return empty ? <p className="muted">{empty}</p> : null
  return (
    <ul className="bullets">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  )
}

function Section({ title, Icon, children, tone }) {
  return (
    <section className={`report-section ${tone ?? ''}`}>
      <h4>
        {Icon && <Icon size={17} aria-hidden="true" />}
        {title}
      </h4>
      {children}
    </section>
  )
}

const LEVEL_TEXT = {
  High: 'High concern found',
  Moderate: 'Moderate concern found',
  Low: 'Low concern found',
  Unclear: 'Unclear concern found',
}

// A short summary at the top: the most serious concern, what to do first, and when to get an expert.
function KeyPoints({ points }) {
  const tone = points.level ? points.level.toLowerCase() : 'none'
  const LevelIcon = points.level ? CONCERN_ICON[points.level] ?? CircleAlert : CheckCircle2
  return (
    <section className={`key-points key-${tone}`} aria-labelledby="key-points-title">
      <h4 id="key-points-title">Key points to consider</h4>
      <ul>
        <li className="key-level">
          <LevelIcon size={20} aria-hidden="true" />
          <span>
            <strong>{points.level ? LEVEL_TEXT[points.level] : 'No clear concern found'}</strong>
            {points.count > 1 && ` (${points.count} concerns, most serious first below)`}
            {!points.level && '. This does not prove the sample is safe.'}
          </span>
        </li>
        {points.firstStep && (
          <li>
            <Sprout size={20} aria-hidden="true" />
            <span><strong>Do this first:</strong> {points.firstStep}</span>
          </li>
        )}
        {points.needsExpert && (
          <li className="key-expert">
            <FlaskConical size={20} aria-hidden="true" />
            <span><strong>Get an expert or laboratory to confirm before you sell, eat or treat.</strong></span>
          </li>
        )}
        {points.uncertainId && (
          <li>
            <Info size={20} aria-hidden="true" />
            <span><strong>The identification is uncertain.</strong> Check the name before relying on this report.</span>
          </li>
        )}
      </ul>
    </section>
  )
}

export default function ResultReport({ result, headingRef, location, proteinName }) {
  const analysis = result?.analysis
  if (!analysis) return null

  const mode = analysis.input_mode ?? result.input_mode ?? 'image_only'
  const basis = MODE_BASIS[mode] ?? MODE_BASIS.image_only
  const ident = analysis.identification ?? {}
  const issues = sortIssues(analysis.potential_issues)
  const points = keyPoints(analysis)
  const showSeen = mode !== 'text_only'
  const showReported = mode !== 'image_only'
  const evidenceLabel = mode === 'text_only' ? 'Reported by you' : mode === 'image_only' ? 'Seen in the photo' : 'Evidence'

  return (
    <article className="report" aria-labelledby="report-title">
      <header className="report-head">
        <h3 id="report-title" ref={headingRef} tabIndex={-1}>
          Screening report
        </h3>
        <span className="badge badge-outline">
          <basis.Icon size={14} aria-hidden="true" />
          {basis.label}
        </span>
      </header>

      <div className="callout callout-info">
        <Info size={18} aria-hidden="true" />
        <p>
          <strong>Screening aid, not a diagnosis.</strong> {basis.text}
        </p>
      </div>

      {analysis.structured === false && (
        <div className="callout callout-warn" role="alert">
          <TriangleAlert size={18} aria-hidden="true" />
          <div>
            <p>
              <strong>The AI reply could not be read in the expected format.</strong> Try again. The raw reply is shown
              below, but treat it with extra caution.
            </p>
            {analysis.raw_analysis && <pre className="raw">{analysis.raw_analysis}</pre>}
          </div>
        </div>
      )}

      <div className="identity-card">
        <span className="identity-icon" aria-hidden="true">
          <Leaf size={24} />
        </span>
        <div className="identity-main">
          <p className="eyebrow">Likely identification</p>
          <h4 className="identity-name">{ident.common_name || 'Identification uncertain'}</h4>
          <p className="identity-meta">
            {ident.scientific_name && ident.scientific_name !== 'Unknown' ? <em>{ident.scientific_name}</em> : 'Scientific name not established'}
            <span aria-hidden="true"> · </span>
            {ident.protein_category || 'Category not established'}
          </p>
        </div>
        <ConfidenceMeter level={ident.confidence || 'Low'} label="identification confidence" />
      </div>
      <KeyPoints points={points} />
      {ident.reasoning && <p className="reasoning">{ident.reasoning}</p>}

      {(showSeen || showReported) && (
        <div className={`obs-grid ${showSeen && showReported ? 'two' : ''}`}>
          {showSeen && (
            <Section title="Seen in the photo" Icon={Activity}>
              <BulletList items={analysis.visible_observations} empty="Nothing specific was noted in the photograph." />
            </Section>
          )}
          {showReported && (
            <Section title="Reported by you" Icon={ClipboardList}>
              <BulletList items={analysis.user_reported_observations} empty="No observations were extracted from your description." />
            </Section>
          )}
        </div>
      )}

      <Section title="Potential concerns" Icon={ShieldAlert}>
        {issues.length === 0 ? (
          <div className="callout callout-ok">
            <CheckCircle2 size={18} aria-hidden="true" />
            <p>
              No clear abnormality was identified from the information provided. This does not prove the sample is safe or
              disease-free.
            </p>
          </div>
        ) : (
          <div className="issue-list">
            {issues.map((issue, index) => {
              const ConcernIcon = CONCERN_ICON[issue.concern_level] ?? CircleAlert
              return (
                <div className={`issue-card concern-${(issue.concern_level || 'Unclear').toLowerCase()}`} key={index}>
                  <div className="issue-top">
                    <h5>{issue.issue}</h5>
                    <span className="concern-pill">
                      <ConcernIcon size={14} aria-hidden="true" />
                      {issue.concern_level} concern
                    </span>
                  </div>
                  {issue.visual_evidence && (
                    <p>
                      <strong>{evidenceLabel}:</strong> {issue.visual_evidence}
                    </p>
                  )}
                  {issue.possible_explanations?.length > 0 && (
                    <div>
                      <p className="small-label">Possible explanations, most likely first</p>
                      <BulletList items={issue.possible_explanations} />
                    </div>
                  )}
                  <div className="issue-foot">
                    {issue.recommended_action && (
                      <p>
                        <strong>Suggested next step:</strong> {issue.recommended_action}
                      </p>
                    )}
                    <ConfidenceMeter level={issue.confidence || 'Low'} label="interpretation confidence" />
                  </div>
                </div>
              )
            })}
          </div>
        )}
        <p className="hint">
          Concern level shows how much attention something deserves. It does not mean a disease has been confirmed.
        </p>
      </Section>

      {analysis.overall_assessment && (
        <Section title="Overall assessment" Icon={Lightbulb}>
          <p>{analysis.overall_assessment}</p>
        </Section>
      )}

      <div className="obs-grid two">
        <Section title="What to do now" Icon={Sprout}>
          <BulletList items={analysis.immediate_actions} empty="No immediate actions suggested." />
        </Section>
        <Section title="Prevention and good practice" Icon={Leaf}>
          <BulletList items={analysis.prevention_and_good_practice} empty="No specific prevention advice." />
        </Section>
      </div>

      <ProfileCard ident={ident} fallbackName={proteinName} location={location} />
      <NutritionHealthCard ident={ident} fallbackName={proteinName} />
      <div className="callout callout-lab">
        <FlaskConical size={20} aria-hidden="true" />
        <div>
          <p>
            <strong>Expert or laboratory confirmation</strong>
          </p>
          <p>{analysis.expert_or_lab_confirmation}</p>
        </div>
      </div>

      <EvidenceNotices evidence={result.evidence} flags={result.flags} />
      <ClaimsPanel claims={result.claims} />

      <footer className="limitations">
        <p>
          <strong>Limitations.</strong> {analysis.standard_limitations}
        </p>
        {analysis.limitations && <p>{analysis.limitations}</p>}
      </footer>
    </article>
  )
}
