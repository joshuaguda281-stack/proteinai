import test, { before, after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { createServer } from 'vite'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

import en from '../src/locales/en.json' with { type: 'json' }
import { DEFAULT_ROUTE, ROUTES, parseHash, routeHref } from '../src/router.js'
import { postForm, requestJson, setTokenProvider } from '../src/api.js'

let server, mods
before(async () => {
  server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' })
  const load = p => server.ssrLoadModule(p)
  mods = {
    TrustBadge: await load('/src/components/TrustBadge.jsx'),
    Account: (await load('/src/components/AccountPanel.jsx')).default,
    Farm: await load('/src/components/FarmPanel.jsx'),
    Result: (await load('/src/components/ResultReport.jsx')).default,
    App: (await load('/src/App.jsx')).default,
    AuthCtx: await load('/src/auth/AuthContext.jsx'),
    I18n: await load('/src/i18n/index.jsx'),
  }
})
after(async () => server?.close())

const html = (c, props, auth) => renderToStaticMarkup(auth ? createElement(mods.AuthCtx.AuthContext.Provider, { value: auth }, createElement(c, props)) : createElement(c, props))
const signedIn = role => ({ status: 'signedIn', user: { display_name: 'Amina', email: 'amina@example.com', role }, signIn() {}, register() {}, signOut() {}, api: async () => ({}) })

// ---------- translation layer ----------

test('translate fills placeholders, falls back to English, and shows the key when a message is missing', () => {
  assert.equal(mods.I18n.translate(en, 'account.signedInAs', { name: 'Amina' }), 'Signed in as Amina')
  assert.equal(mods.I18n.translate({}, 'nav.analyse'), 'Analyse sample') // a language missing a key falls back to English
  assert.equal(mods.I18n.translate(en, 'no.such.key'), 'no.such.key')
  assert.equal(mods.I18n.translate(en, 'trust.count', {}), '{count} labelled statements') // unknown placeholder is left visible
})

function sourceFiles(dir) {
  return readdirSync(dir).flatMap(name => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? sourceFiles(path) : /\.jsx?$/.test(name) ? [path] : []
  })
}

test('every translation key used in the code exists in the English messages', () => {
  const missing = []
  for (const file of sourceFiles('src')) {
    const text = readFileSync(file, 'utf8')
    for (const m of text.matchAll(/\bt\(\s*'([\w.]+)'/g)) if (!(m[1] in en)) missing.push(`${file}: ${m[1]}`)
    for (const m of text.matchAll(/labelKey:\s*'([\w.]+)'/g)) if (!(m[1] in en)) missing.push(`${file}: ${m[1]}`)
  }
  assert.deepEqual(missing, [])
})

test('every trust label and flag has a name and a help text', () => {
  for (const label of ['verified', 'image_observation', 'user_submitted', 'computed', 'ai_generated', 'demo']) {
    assert.ok(en[`trust.${label}`], label)
    assert.ok(en[`trust.${label}.help`], `${label}.help`)
  }
  for (const flag of ['unverified_dose_withheld', 'unstructured_model_output']) assert.ok(en[`flag.${flag}`], flag)
})

// ---------- routing ----------

test('hash routes parse safely and unknown routes fall back to the default', () => {
  assert.equal(parseHash('#/farm'), 'farm')
  assert.equal(parseHash('#farm'), 'farm')
  assert.equal(parseHash('#/account?x=1'), 'account')
  assert.equal(parseHash('#/nonsense'), DEFAULT_ROUTE)
  assert.equal(parseHash(''), DEFAULT_ROUTE)
  assert.equal(parseHash(undefined), DEFAULT_ROUTE)
  assert.equal(routeHref('guide'), '#/guide')
  for (const route of ROUTES) assert.equal(parseHash(routeHref(route)), route)
})

// ---------- tokens and requests ----------

function recorder(status = 200, payload = {}) {
  const calls = []
  const impl = async (url, init) => {
    calls.push({ url, init })
    return new Response(status === 204 ? null : JSON.stringify(payload), { status })
  }
  return { impl, calls }
}

test('requests carry the bearer token only when signed in and only when asked', async () => {
  const { impl, calls } = recorder(200, { ok: true })
  setTokenProvider(() => 'tok123')
  await requestJson('GET', 'v1/farms', undefined, { fetchImpl: impl })
  await requestJson('POST', 'v1/auth/login', { a: 1 }, { fetchImpl: impl, auth: false })
  assert.equal(calls[0].init.headers.Authorization, 'Bearer tok123')
  assert.equal(calls[1].init.headers.Authorization, undefined)
  assert.equal(calls[1].init.headers['Content-Type'], 'application/json')
  assert.equal(calls[1].init.body, '{"a":1}')
  assert.match(calls[0].url, /\/api\/v1\/farms$/)
  setTokenProvider(() => null)
  await requestJson('GET', 'v1/farms', undefined, { fetchImpl: impl })
  assert.equal(calls[2].init.headers.Authorization, undefined)
})

test('analysis form posts attach the token when signed in and still work anonymously', async () => {
  const { impl, calls } = recorder(200, { success: true })
  setTokenProvider(() => 'tok123')
  await postForm('analyze', new FormData(), { fetchImpl: impl })
  setTokenProvider(() => null)
  await postForm('analyze', new FormData(), { fetchImpl: impl })
  assert.equal(calls[0].init.headers.Authorization, 'Bearer tok123')
  assert.equal(calls[1].init.headers.Authorization, undefined)
})

test('204 responses return null and errors carry the HTTP status', async () => {
  assert.equal(await requestJson('DELETE', 'v1/farms/1', undefined, { fetchImpl: recorder(204).impl }), null)
  await assert.rejects(requestJson('GET', 'v1/farms', undefined, { fetchImpl: recorder(401, { detail: 'Please sign in to continue.' }).impl }), err => err.status === 401 && /sign in/.test(err.message))
  await assert.rejects(requestJson('GET', 'x', undefined, { fetchImpl: recorder(429, { detail: 'Too many requests. Please wait a moment and try again.' }).impl }), err => err.status === 429)
})

test('simultaneous session refreshes share one request, so a doubled page load cannot trip theft detection', async () => {
  const { impl, calls } = recorder(200, { access_token: 'a', expires_at: new Date().toISOString(), user: {} })
  const [a, b, c] = await Promise.all([mods.AuthCtx.refreshSession(impl), mods.AuthCtx.refreshSession(impl), mods.AuthCtx.refreshSession(impl)])
  assert.equal(calls.length, 1)
  assert.equal(a, b)
  assert.equal(b, c)
  await mods.AuthCtx.refreshSession(impl) // a later refresh makes a new request
  assert.equal(calls.length, 2)
})

// ---------- trust labels ----------

test('each trust label renders as words plus an icon, with an explanation', () => {
  const { TrustBadge } = mods.TrustBadge
  const expected = { verified: 'Verified source', image_observation: 'Seen in the photo', user_submitted: 'Reported by you', computed: 'Calculated', ai_generated: 'AI suggestion', demo: 'Demo data' }
  for (const [label, text] of Object.entries(expected)) {
    const out = html(TrustBadge, { label })
    assert.match(out, new RegExp(`>${text}<|${text}</span>`))
    assert.match(out, /<svg/)
    assert.match(out, /title="[^"]{15,}"/)
  }
  assert.match(html(TrustBadge, { label: 'made_up' }), /AI suggestion/) // an unknown label is never shown as more trustworthy
})

test('the claims panel lists every statement with its label and only the labels in use', () => {
  const claims = [
    { text: 'Larvae look tan.', provenance: 'image_observation' },
    { text: 'The user reports a damp week.', provenance: 'user_submitted' },
    { text: 'Check humidity.', provenance: 'ai_generated' },
  ]
  const out = html(mods.TrustBadge.ClaimsPanel, { claims })
  assert.match(out, /3 labelled statements/)
  for (const c of claims) assert.match(out, new RegExp(c.text.replace('.', '\\.')))
  assert.doesNotMatch(out, /Verified source/)
  assert.equal(html(mods.TrustBadge.ClaimsPanel, { claims: [] }), '')
  assert.equal(html(mods.TrustBadge.ClaimsPanel, {}), '')
})

test('notices say when no sources backed an answer and when doses were withheld', () => {
  const { EvidenceNotices } = mods.TrustBadge
  const out = html(EvidenceNotices, { evidence: { passages_retrieved: 0 }, flags: ['unverified_dose_withheld'] })
  assert.match(out, /No supporting sources were retrieved/)
  assert.match(out, /Application rates for pesticides or fertilisers were withheld/)
  assert.equal(html(EvidenceNotices, { evidence: { passages_retrieved: 2 }, flags: [] }), '')
  assert.equal(html(EvidenceNotices, {}), '')
})

test('the analysis report shows the labelled statements and notices without losing the existing sections', () => {
  const result = {
    input_mode: 'text_only',
    analysis: { input_mode: 'text_only', structured: true, identification: { common_name: 'Mealworm larvae', confidence: 'Low' }, visible_observations: [], user_reported_observations: ['Dark patches.'], potential_issues: [], immediate_actions: [], prevention_and_good_practice: [], expert_or_lab_confirmation: 'Ask an expert.', standard_limitations: 'Standard limitation text.' },
    claims: [{ text: 'The user reports dark patches.', provenance: 'user_submitted' }],
    evidence: { passages_retrieved: 0 },
    flags: [],
  }
  const out = html(mods.Result, { result })
  assert.match(out, /Where each statement came from/)
  assert.match(out, /No supporting sources were retrieved/)
  assert.match(out, /Screening aid, not a diagnosis/)
  assert.match(out, /Standard limitation text\./)
})

// ---------- account and farm pages ----------

test('signed-out account page offers sign in and account creation with labelled fields', () => {
  const out = html(mods.Account, {})
  assert.match(out, /role="tablist"/)
  assert.match(out, /Sign in/)
  assert.match(out, /Create account/)
  assert.match(out, /<label[^>]*for="acc-email"[^>]*>Email/)
  assert.match(out, /<label[^>]*for="acc-password"[^>]*>Password/)
  assert.match(out, /Accounts are optional/)
  assert.match(out, /aria-label="Show password"/)
})

test('signed-in account page shows the user and sign-out, with the farm link for farmers only', () => {
  const farmer = html(mods.Account, {}, signedIn('farmer'))
  assert.match(farmer, /Signed in as Amina/)
  assert.match(farmer, /amina@example\.com/)
  assert.match(farmer, /Sign out/)
  assert.match(farmer, /href="#\/farm"/)
  assert.doesNotMatch(html(mods.Account, {}, signedIn('consumer')), /href="#\/farm"/)
})

test('farm page asks signed-out users to sign in and tells consumers it is for farmers', () => {
  assert.match(html(mods.Farm.default, {}), /Sign in with a farmer account/)
  assert.match(html(mods.Farm.default, {}, signedIn('consumer')), /Farm details are for farmer accounts/)
  assert.match(html(mods.Farm.default, {}, { ...signedIn('farmer') }), /Farmer profile/)
})

test('farm form body turns empty fields into null and keeps the 20 acre example intact', () => {
  const { farmBody } = mods.Farm
  const body = farmBody({ name: ' Kisumu plot ', region_id: 'r1', area_value: '20', area_unit: 'acre', water_source: ' borehole ', power_source: '', connectivity: '  ', notes: '' })
  assert.deepEqual(body, { name: 'Kisumu plot', region_id: 'r1', area_value: 20, area_unit: 'acre', water_source: 'borehole', power_source: null, connectivity: null, notes: null })
  const noArea = farmBody({ name: 'x', region_id: '', area_value: '', area_unit: 'acre', water_source: '', power_source: '', connectivity: '', notes: '' })
  assert.equal(noArea.area_value, null)
  assert.equal(noArea.area_unit, null) // a unit without a value is never sent
  assert.equal(noArea.region_id, null)
})

test('the app shows the new navigation and keeps the existing screens', () => {
  const out = html(mods.App, {})
  for (const label of ['Analyse sample', 'Farmer Guide', 'My farm', 'How it works']) assert.match(out, new RegExp(label))
  assert.match(out, /href="#\/farm"/)
  assert.match(out, /href="#\/account"/)
  assert.match(out, /Skip to main content/)
  assert.match(out, /aria-current="page"/)
  assert.match(out, /Get farming guidance/)
})

test('the session marker is read from the cookie string and nothing else counts', () => {
  const { hasSessionMarker } = mods.AuthCtx
  assert.equal(hasSessionMarker('proteinai_has_session=1'), true)
  assert.equal(hasSessionMarker('a=b; proteinai_has_session=1; c=d'), true)
  assert.equal(hasSessionMarker(''), false)
  assert.equal(hasSessionMarker('proteinai_has_session=0'), false)
  assert.equal(hasSessionMarker('x_proteinai_has_session=1'), false)
  assert.equal(hasSessionMarker('proteinai_refresh=abc'), false) // the real token cookie is not what it looks for
})
