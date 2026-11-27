import { useState } from 'react'
import { ChefHat, LoaderCircle, ShieldAlert, TriangleAlert } from 'lucide-react'
import { TrustBadge } from './TrustBadge'
import { requestJson } from '../api'
import { useT } from '../i18n'

export function RecipeView({ recipe }) {
  const { t } = useT()
  return (
    <article className="recipe">
      <header>
        <h3>{recipe.title}</h3>
        {recipe.description && <p>{recipe.description}</p>}
        <p className="hint">
          {[recipe.servings && `${t('recipe.servings')}: ${recipe.servings}`, recipe.prep_minutes != null && `${t('recipe.prepTime')} ${t('recipe.minutes', { count: recipe.prep_minutes })}`, recipe.cook_minutes != null && `${t('recipe.cookTime')} ${t('recipe.minutes', { count: recipe.cook_minutes })}`].filter(Boolean).join(' · ')}
        </p>
        <TrustBadge label="ai_generated" /> <span className="hint">{recipe.label}</span>
      </header>
      <div className="recipe-cols">
        <div>
          <h4 className="small-label">{t('recipe.ingredients')}</h4>
          <ul className="bullets">{recipe.ingredients.map((i, k) => <li key={k}>{[i.quantity, i.item].filter(Boolean).join(' ')}</li>)}</ul>
        </div>
        <div>
          <h4 className="small-label">{t('recipe.steps')}</h4>
          <ol className="steps-ol">{recipe.steps.map((s, k) => <li key={k}>{s}</li>)}</ol>
        </div>
      </div>
      {recipe.preparation_notes && <p><strong>{t('recipe.prep')}:</strong> {recipe.preparation_notes}</p>}
      {recipe.serving_suggestion && <p><strong>{t('recipe.serve')}:</strong> {recipe.serving_suggestion}</p>}
      {recipe.storage_tip && <p><strong>{t('recipe.storage')}:</strong> {recipe.storage_tip}</p>}
      <div className="callout callout-warn">
        <ShieldAlert size={18} aria-hidden="true" />
        <div>
          <p><strong>{t('recipe.safety')}</strong></p>
          <ul className="bullets">{recipe.safety_notes.map((s, k) => <li key={k}>{s}</li>)}</ul>
        </div>
      </div>
      <div className="callout callout-warn">
        <TriangleAlert size={18} aria-hidden="true" />
        <div>
          <p><strong>{t('recipe.allergens')}</strong></p>
          <ul className="bullets">{recipe.allergen_notes.map((s, k) => <li key={k}>{s}</li>)}</ul>
          <p className="hint">{recipe.precaution_note}</p>
        </div>
      </div>
    </article>
  )
}

export default function RecipeCard({ proteinSlug }) {
  const { t } = useT()
  const [servings, setServings] = useState(2)
  const [note, setNote] = useState('')
  const [recipe, setRecipe] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function make() {
    setBusy(true)
    setError('')
    try {
      const data = await requestJson('POST', 'v1/ai/consumer/recipe', { protein_slug: proteinSlug, servings: Number(servings), dietary_note: note.trim() })
      setRecipe(data.recipe)
    } catch (err) {
      setError(err.message || t('recipe.failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="detail-card" aria-labelledby="recipe-title">
      <h2 id="recipe-title" className="detail-title"><ChefHat size={20} aria-hidden="true" /> {t('recipe.title')}</h2>
      <p className="muted">{t('recipe.intro')}</p>
      <div className="form-row">
        <div className="field">
          <label htmlFor="recipe-servings">{t('recipe.servings')}</label>
          <select id="recipe-servings" value={servings} onChange={e => setServings(e.target.value)} disabled={busy}>
            {[1, 2, 3, 4, 6, 8, 10, 12].map(n => <option key={n} value={n}>{n}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="recipe-note">{t('recipe.note')}</label>
          <input id="recipe-note" type="text" maxLength={200} value={note} placeholder={t('recipe.notePlaceholder')} onChange={e => setNote(e.target.value)} disabled={busy} />
        </div>
      </div>
      <button type="button" className="btn btn-primary" onClick={make} disabled={busy}>
        {busy ? <><LoaderCircle className="spin" size={18} aria-hidden="true" /> {t('recipe.making')}</> : <><ChefHat size={18} aria-hidden="true" /> {t(recipe ? 'recipe.again' : 'recipe.make')}</>}
      </button>
      {error && <div className="callout callout-error" role="alert"><ShieldAlert size={18} aria-hidden="true" /><p>{error}</p></div>}
      {recipe && <RecipeView recipe={recipe} />}
    </section>
  )
}
