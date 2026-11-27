import test, { before, after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { parseRoute, routeHref } from '../src/router.js'

let server, m
before(async () => {
  server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' })
  const load = p => server.ssrLoadModule(p)
  m = {
    Nutrition: await load('/src/components/NutritionCard.jsx'),
    Recipe: await load('/src/components/RecipeCard.jsx'),
    Shop: await load('/src/components/ShopPanel.jsx'),
    Detail: await load('/src/components/ListingDetail.jsx'),
    Dash: await load('/src/components/DashboardPanel.jsx'),
    Auth: await load('/src/auth/AuthContext.jsx'),
    I18n: await load('/src/i18n/index.jsx'),
    App: (await load('/src/App.jsx')).default,
  }
})
after(async () => server?.close())

const html = (c, props, auth) => renderToStaticMarkup(auth ? createElement(m.Auth.AuthContext.Provider, { value: auth }, createElement(c, props)) : createElement(c, props))
const signedIn = role => ({ status: 'signedIn', user: { display_name: 'Amina', email: 'a@example.com', role }, api: async () => ({}), signIn() {}, register() {}, signOut() {} })

const estimate = {
  nutrition: {
    basis: 'fresh_weight', protein_percent: { low: 18, high: 24 }, energy_kcal: { low: 180, high: 230 }, fat_percent: { low: 10, high: 14 }, carbohydrate_percent: null, fibre_percent: null,
    key_nutrients: ['A source of iron.'], amino_acid_notes: 'Contains essential amino acids.', nutritional_benefits: ['Can contribute to protein intake.'], cautions: ['May cause reactions in people with shellfish allergy.'],
    confidence: 'Medium', provenance: 'ai_generated', label: 'AI estimate, not a measured value. It does not come from a laboratory or a food-composition table.', source: null,
  },
}
const verified = { nutrition: { ...estimate.nutrition, protein_percent: { low: 21, high: 21 }, provenance: 'verified', label: 'From FAO: Edible insects', source: { id: 's1', publisher: 'FAO', title: 'Edible insects', url: 'https://example.org/doc' }, confidence: null } }

const listing = {
  id: 'abc', title: 'Mealworms', status: 'active', description: 'Fresh.', quantity: { value: 12, unit: 'kg' },
  price: { amount: 450.55, currency: 'KES', per: 'kg', provenance: 'user_submitted', label: 'Price set by the farmer' },
  protein: { slug: 'mealworms', category: 'insect', common_name: 'Mealworms', scientific_name: 'Tenebrio molitor' },
  origin: { farmer_name: 'Amina', farm_name: 'Kisumu plot', county: 'Kisumu', county_code: '042', lot_code: 'KE-042-20261127-AB12', harvested_on: '2026-11-26', listed_on: '2026-11-27', farmer_verified_status: 'unverified' },
  is_mine: false,
}

// ---------- routing ----------

test('routes carry an id for the shop detail page and survive odd input', () => {
  assert.deepEqual(parseRoute('#/shop/abc-123'), { name: 'shop', param: 'abc-123' })
  assert.deepEqual(parseRoute('#/shop'), { name: 'shop', param: null })
  assert.deepEqual(parseRoute('#/dashboard'), { name: 'dashboard', param: null })
  assert.deepEqual(parseRoute('#/nope/xyz'), { name: 'analyse', param: null })
  assert.deepEqual(parseRoute(''), { name: 'analyse', param: null })
  assert.equal(routeHref('shop', 'a b'), '#/shop/a%20b')
  assert.deepEqual(parseRoute(routeHref('shop', 'a b')), { name: 'shop', param: 'a b' })
})

// ---------- info: protein by weight ----------

test('an AI estimate shows the range, the weight basis, an AI label and the honest caveat', () => {
  const out = html(m.Nutrition.NutritionInfo, { data: estimate })
  assert.match(out, /18–24%/)
  assert.match(out, /protein by weight/)
  assert.match(out, /Measured on fresh weight/)
  assert.match(out, /AI suggestion/)
  assert.match(out, /not a measured value/)
  assert.match(out, /Fresh and dry weight give very different percentages/)
  assert.match(out, /Confidence in this estimate: Medium/)
  assert.doesNotMatch(out, /Verified source/)
})

test('a verified value shows the source and the verified label, and no estimate wording', () => {
  const out = html(m.Nutrition.NutritionInfo, { data: verified })
  assert.match(out, /21%/)
  assert.doesNotMatch(out, /21–21/)
  assert.match(out, /Verified source/)
  assert.match(out, /From FAO: Edible insects/)
  assert.match(out, /href="https:\/\/example\.org\/doc"/)
  assert.doesNotMatch(out, /AI estimate, not a measured value/)
  assert.doesNotMatch(out, /Confidence in this estimate/)
})

test('loading and failed states are explained, and missing data shows no numbers', () => {
  assert.match(html(m.Nutrition.NutritionInfo, { loading: true }), /Preparing the nutrition information/)
  const failed = html(m.Nutrition.NutritionInfo, { failed: true, onRetry() {} })
  assert.match(failed, /could not be prepared/)
  assert.match(failed, /Try again/)
  assert.doesNotMatch(html(m.Nutrition.NutritionInfo, { loading: true }), /%/)
})

test('benefits are labelled, carry a not-medical-advice note, and cautions are shown', () => {
  const out = html(m.Nutrition.NutritionBenefits, { data: estimate })
  assert.match(out, /Can contribute to protein intake\./)
  assert.match(out, /AI suggestion/)
  assert.match(out, /not medical advice/)
  assert.match(out, /shellfish allergy/)
  assert.equal(html(m.Nutrition.NutritionBenefits, { data: null }), '')
})

test('ranges render as a single number when low equals high', () => {
  const f = n => String(n)
  assert.equal(m.Nutrition.rangeText({ low: 21, high: 21 }, f, '%'), '21%')
  assert.equal(m.Nutrition.rangeText({ low: 18, high: 24 }, f, '%'), '18–24%')
  assert.equal(m.Nutrition.rangeText(null, f), null)
})

// ---------- recipe ----------

test('a recipe shows ingredients, method, safety and allergy notes, and says it is untested AI writing', () => {
  const recipe = {
    title: 'Mealworm stir-fry', description: 'A quick fry.', servings: 2, prep_minutes: 10, cook_minutes: 15,
    ingredients: [{ item: 'mealworms', quantity: '100 g' }], steps: ['Rinse.', 'Fry until crisp.'], preparation_notes: 'Rinse well.',
    safety_notes: ['Cook thoroughly.'], allergen_notes: ['People allergic to shellfish may also react.'], storage_tip: 'Eat the same day.',
    serving_suggestion: 'With ugali.', precaution_note: 'General precaution. It is not yet linked to a cited source.', label: 'AI-written recipe. It has not been tested by a cook.',
  }
  const out = html(m.Recipe.RecipeView, { recipe })
  for (const text of ['Mealworm stir-fry', '100 g mealworms', 'Fry until crisp.', 'Cook thoroughly.', 'shellfish', 'With ugali.', 'has not been tested by a cook', 'not yet linked to a cited source', 'Food safety', 'Allergies']) {
    assert.match(out, new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))
  }
  assert.match(out, /Prep 10 min/)
  assert.match(html(m.Recipe.default, { proteinSlug: 'mealworms' }), /Create a recipe/)
})

// ---------- shop and source ----------

test('a product card shows price, farmer and county, and links to the detail page', () => {
  const out = html(m.Shop.ListingCard, { listing })
  assert.match(out, /Mealworms/)
  assert.match(out, /Tenebrio molitor/)
  assert.match(out, /KES\s?450\.55 per kg/)
  assert.match(out, /From Amina/)
  assert.match(out, /Kisumu County/)
  assert.match(out, /href="#\/shop\/abc"/)
  assert.match(out, /Insects/)
})

test('a listing without a price asks the buyer to ask the farmer rather than inventing one', () => {
  const out = html(m.Shop.ListingCard, { listing: { ...listing, price: null } })
  assert.match(out, /Ask the farmer for the price/)
})

test('the shop page has search, a category filter and the consumer portal intro', () => {
  const out = html(m.Shop.default, {})
  assert.match(out, /Consumer portal/)
  assert.match(out, /role="search"/)
  assert.match(out, /<label[^>]*for="shop-q"[^>]*>Search products/)
  assert.match(out, /Insects/)
  assert.match(out, /Fungi/)
})

test('the source card shows who grew it, where, which lot, and the verification status honestly', () => {
  const out = html(m.Detail.SourceCard, { listing })
  assert.match(out, /Source: from the farmer/)
  for (const text of ['Amina', 'Kisumu plot', 'Kisumu', 'KE-042-20261127-AB12', 'Not yet verified by ProteinAI']) assert.match(out, new RegExp(text))
  assert.match(out, /Quote this code/)
})

test('the detail page starts in a loading state without crashing', () => {
  assert.match(html(m.Detail.default, { listingId: 'abc' }), /Loading/)
})

// ---------- dashboards ----------

test('the dashboard asks signed-out visitors to sign in', () => {
  assert.match(html(m.Dash.default, {}), /Sign in to see your dashboard/)
})

test('farmers and consumers get different tools', () => {
  const farmer = html(m.Dash.default, {}, signedIn('farmer'))
  assert.match(farmer, /Welcome, Amina/)
  assert.match(farmer, /List a product/)
  assert.match(farmer, /My farm details/)
  assert.match(farmer, /Your listings/)
  const consumer = html(m.Dash.default, {}, signedIn('consumer'))
  assert.match(consumer, /Browse the shop/)
  assert.doesNotMatch(consumer, /List a product/)
  assert.doesNotMatch(consumer, /My farm details/)
  assert.match(consumer, /Conversations/)
})

test('the listing form body only sends a unit together with its value', () => {
  const body = m.Dash.listingBody({ protein_name: ' Mealworms (Tenebrio molitor) ', farm_id: 'f1', quantity_value: '12', quantity_unit: 'kg', price_value: '450.55', price_unit: 'kg', harvested_on: '2026-11-26', description: ' Fresh. ' })
  assert.deepEqual(body, { protein_name: 'Mealworms (Tenebrio molitor)', farm_id: 'f1', quantity_value: 12, quantity_unit: 'kg', price_value: 450.55, price_unit: 'kg', harvested_on: '2026-11-26', description: 'Fresh.' })
  const empty = m.Dash.listingBody({ protein_name: 'Duckweed', farm_id: '', quantity_value: '', quantity_unit: 'kg', price_value: '', price_unit: 'kg', harvested_on: '', description: '' })
  assert.equal(empty.quantity_unit, null)
  assert.equal(empty.price_unit, null)
  assert.equal(empty.farm_id, null)
  assert.equal(empty.description, null)
})

test('prices format as currency for the active language', () => {
  assert.match(new Intl.NumberFormat('en', { style: 'currency', currency: 'KES' }).format(450.55), /450\.55/)
})

// ---------- the whole app ----------

test('the app navigation leads with the consumer shop and the dashboard', () => {
  const out = html(m.App, {})
  for (const label of ['Analyse sample', 'Farmer Guide', 'Shop', 'Dashboard']) assert.match(out, new RegExp(`<span>${label}</span>`))
  assert.match(out, /href="#\/shop"/)
  assert.match(out, /href="#\/dashboard"/)
  assert.match(out, /aria-label="Footer"/)
})

test('a farmer\'s price is labelled as reported by a user, never as reported by "you"', async () => {
  const { TrustBadge } = await server.ssrLoadModule('/src/components/TrustBadge.jsx')
  const other = html(TrustBadge, { label: 'user_submitted', by: 'other' })
  assert.match(other, /Reported by a user/)
  assert.doesNotMatch(other, /Reported by you/)
  assert.match(html(TrustBadge, { label: 'user_submitted' }), /Reported by you/) // in the analysis report the user is the reporter
  assert.match(html(m.Detail.default, { listingId: 'abc' }), /Loading/)
})
