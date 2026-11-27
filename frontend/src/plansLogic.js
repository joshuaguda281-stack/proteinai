// Pure helpers for the farm plans screen. No React, so they can be unit-tested with plain Node.
export const MAX_ENTERPRISES = 8

export const EMPTY_ENTERPRISE = { name: '', weight: '1', min_area: '' }

// Shillings from minor units (cents), for display. Null stays null so the screen can say "not entered".
export function kes(minor) {
  if (minor === null || minor === undefined) return null
  return minor / 100
}

function num(value) {
  const text = String(value ?? '').trim()
  return text === '' ? null : Number(text)
}

// Enterprises with a name, in the shape the API expects. Blank rows are dropped.
export function enterprisesBody(rows) {
  return rows
    .filter(row => row.name.trim())
    .map(row => {
      const body = { name: row.name.trim(), weight: num(row.weight) ?? 1 }
      const min = num(row.min_area)
      if (min !== null) body.min_area = min
      if (row.ai_notes) body.ai_notes = row.ai_notes
      return body
    })
}

// Why the form cannot be sent yet, or '' when it can.
export function validatePlanForm(form) {
  const names = form.enterprises.filter(row => row.name.trim())
  if (!form.name.trim()) return 'Give the plan a name.'
  if (!form.farm_id) {
    const area = num(form.total_area_value)
    if (area === null || !(area > 0)) return 'Enter the total area, or choose a farm that has its area filled in.'
  }
  if (names.length === 0) return 'Add at least one enterprise, for example tilapia or black soldier fly.'
  if (names.some(row => !(num(row.weight) > 0))) return 'Each priority must be a number above zero.'
  const reserve = num(form.reserve_percent)
  if (reserve === null || reserve < 0 || reserve >= 60) return 'Keep the reserve between 0 and 59 percent.'
  return ''
}

export function planBody(form) {
  const body = {
    name: form.name.trim(),
    reserve_percent: num(form.reserve_percent) ?? 10,
    goals: form.goals.trim(),
    water: form.water.trim(),
    labour: form.labour.trim(),
    budget: form.budget.trim(),
    enterprises: enterprisesBody(form.enterprises),
  }
  if (form.farm_id) body.farm_id = form.farm_id
  const area = num(form.total_area_value)
  if (area !== null) {
    body.total_area_value = area
    body.area_unit = form.area_unit
  }
  return body
}

// What the AI endpoint needs: names only. The server decides the priorities and the areas are recalculated.
export function aiPlanBody(form) {
  const { name, ...rest } = planBody(form)
  void name
  return { ...rest, enterprises: form.enterprises.map(row => row.name.trim()).filter(Boolean) }
}

// Turns the AI suggestions into form rows. The farmer's own names stay; priorities become the weights.
export function rowsFromSuggestions(enterprises) {
  return enterprises.slice(0, MAX_ENTERPRISES).map(e => ({
    name: e.name,
    weight: String(e.priority ?? 1),
    min_area: '',
    ai_notes: { why: e.why, considerations: e.considerations, things_to_check: e.things_to_check, risks: e.risks, category: e.category },
  }))
}

export function assumptionsToForm(assumptions) {
  const a = assumptions ?? {}
  return {
    cost_lines: (a.cost_lines ?? []).map(l => ({
      category: l.category,
      description: l.description ?? '',
      amount: String(l.amount_minor / 100),
      basis: l.basis ?? 'total',
    })),
    yield_per_area: a.yield_per_area ?? '',
    yield_unit: a.yield_unit ?? 'kg',
    price: a.price_minor === null || a.price_minor === undefined ? '' : String(a.price_minor / 100),
  }
}

export function assumptionsBody(form) {
  const yieldValue = num(form.yield_per_area)
  const price = num(form.price)
  return {
    cost_lines: form.cost_lines
      .filter(l => l.category.trim() && num(l.amount) !== null)
      .map(l => ({ category: l.category.trim(), description: (l.description ?? '').trim(), amount: num(l.amount), basis: l.basis })),
    yield_per_area: yieldValue,
    yield_unit: yieldValue === null ? null : form.yield_unit,
    price,
  }
}
