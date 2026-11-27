// Pure helpers for the field-guide profile. No React, so they can be tested with plain Node.
// The name to look up: what the analysis identified, or else what the user typed as the protein.
export function profileRequest(ident, fallbackName, location) {
  const identified = (ident?.common_name ?? '').trim()
  const name = identified && !/uncertain|unknown/i.test(identified) ? identified : (fallbackName ?? '').trim()
  if (name.length < 2) return null
  const sci = (ident?.scientific_name ?? '').trim()
  const body = { name: name.slice(0, 160), location: (location ?? '').trim().slice(0, 200) }
  if (sci && sci !== 'Unknown' && name === identified) body.scientific_name = sci.slice(0, 160)
  return body
}

// The profile as ordered sections. Empty sections are left out. `important` sections are highlighted on screen.
export function profileSections(profile) {
  if (!profile) return []
  const list = [
    ['Where it does well: climate', profile.climate],
    ['Where it is grown', profile.regions],
    [profile.medium_label || 'Soils', profile.medium_advice],
    ['Where it does poorly', profile.avoid],
    ['Growing practice', profile.growing_practice],
    ['Recommendations', profile.recommendations],
    ['Advice for your location', profile.location_advice, true],
    ['Common problems', profile.common_problems],
    ['Uses and markets', profile.uses_and_markets],
    ['Where to get seed or stock', profile.where_to_get_seed_or_stock],
    ['For buyers and home cooks', profile.for_consumers],
    ['Check locally before you commit', profile.things_to_verify, true],
  ]
  return list
    .filter(([, items]) => Array.isArray(items) && items.length > 0)
    .map(([title, items, important]) => ({ title, items, important: Boolean(important) }))
}

// One line of detail for a variety: where it does well, its soil and what it is best for. Empty parts are left out.
export function varietyDetails(v) {
  return [
    v?.suited_areas && `Does well: ${v.suited_areas}`,
    v?.soil && `Soil: ${v.soil}`,
    v?.best_for && `Best for: ${v.best_for}`,
  ].filter(Boolean)
}

// Range text such as "35-40%". Equal ends show one number.
export function percentRange(range) {
  if (!range) return null
  const fmt = n => (Number.isInteger(n) ? String(n) : n.toFixed(1))
  return range.low === range.high ? `${fmt(range.low)}%` : `${fmt(range.low)}-${fmt(range.high)}%`
}

const BASIS_WORDS = { fresh_weight: 'fresh weight', dry_matter: 'dry weight', as_sold: 'weight as sold', unspecified: 'weight (basis not stated)' }
export function basisText(basis) {
  return BASIS_WORDS[basis] ?? BASIS_WORDS.unspecified
}
