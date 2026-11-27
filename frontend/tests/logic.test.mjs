import test from 'node:test'
import assert from 'node:assert/strict'
import { LIMITS, apiUrl, gatewayMessage, buildAnalysisForm, postForm, readResponse, validateAnalysisInput } from '../src/api.js'
import { PROTEIN_CATEGORIES, filterSuggestions, suggestionValue } from '../src/data/proteinSuggestions.js'

const png = new File([new Uint8Array(100)], 'larvae.png', { type: 'image/png' })

// ---------- protein suggestions ----------

test('suggestions cover insects, legumes, plant proteins, fungi, algae and emerging sources', () => {
  const names = PROTEIN_CATEGORIES.map(c => c.category.toLowerCase()).join(' | ')
  for (const word of ['insect', 'legume', 'plant', 'fungi', 'algae', 'emerging']) assert.ok(names.includes(word), word)
})

test('empty query returns every suggestion', () => {
  const total = PROTEIN_CATEGORIES.reduce((n, c) => n + c.items.length, 0)
  assert.equal(filterSuggestions('').reduce((n, g) => n + g.items.length, 0), total)
})

test('search matches common names, scientific names, keywords and categories', () => {
  const labels = q => filterSuggestions(q).flatMap(g => g.items.map(i => i.label))
  assert.ok(labels('mealworm').includes('Mealworms'))
  assert.ok(labels('tenebrio').includes('Mealworms'))
  assert.ok(labels('peanut').includes('Groundnuts')) // keyword
  assert.ok(labels('cricket').length >= 2)
  assert.ok(labels('algae').includes('Spirulina')) // category
  assert.ok(labels('  BLACK   soldier ').includes('Black soldier fly larvae'))
  assert.ok(labels('Pleurotus').includes('Oyster mushrooms'))
})

test('unknown protein returns no suggestions and does not throw', () => {
  assert.deepEqual(filterSuggestions('zzz-unheard-of protein'), [])
})

test('choosing a suggestion yields a value with the scientific name', () => {
  const mealworm = PROTEIN_CATEGORIES.flatMap(c => c.items).find(i => i.label === 'Mealworms')
  assert.equal(suggestionValue(mealworm), 'Mealworms (Tenebrio molitor)')
  assert.equal(suggestionValue({ label: 'Tofu' }), 'Tofu')
})

// ---------- validation for the three modes ----------

test('image mode needs a valid image only', () => {
  assert.match(validateAnalysisInput({ mode: 'image', file: null, description: '' }), /photograph/)
  assert.equal(validateAnalysisInput({ mode: 'image', file: png, description: '' }), '')
  const pdf = new File(['x'], 'a.pdf', { type: 'application/pdf' })
  assert.match(validateAnalysisInput({ mode: 'image', file: pdf, description: '' }), /JPEG, PNG/)
  const big = { name: 'big.png', type: 'image/png', size: LIMITS.imageBytes + 1 }
  assert.match(validateAnalysisInput({ mode: 'image', file: big, description: '' }), /8 MB/)
})

test('text mode rejects empty, whitespace-only, too short and too long descriptions', () => {
  assert.match(validateAnalysisInput({ mode: 'text', description: '' }), /Write a short description/)
  assert.match(validateAnalysisInput({ mode: 'text', description: '     ' }), /Write a short description/)
  assert.match(validateAnalysisInput({ mode: 'text', description: 'dark' }), /at least 10/)
  assert.match(validateAnalysisInput({ mode: 'text', description: 'a'.repeat(LIMITS.description + 1) }), /under 4000/)
  assert.equal(validateAnalysisInput({ mode: 'text', description: 'Larvae have dark patches.' }), '')
})

test('image plus text mode needs both, but a short note is fine', () => {
  assert.match(validateAnalysisInput({ mode: 'both', file: null, description: 'dark spots' }), /photograph/)
  assert.match(validateAnalysisInput({ mode: 'both', file: png, description: '' }), /Write a short description/)
  assert.equal(validateAnalysisInput({ mode: 'both', file: png, description: 'dark' }), '')
})

test('unknown mode is rejected', () => {
  assert.ok(validateAnalysisInput({ mode: 'nope' }))
})

// ---------- request bodies ----------

test('image mode sends the image and no description, even if text is typed', () => {
  const body = buildAnalysisForm({ mode: 'image', file: png, description: 'ignored', proteinContext: 'Mealworms', location: 'Kenya' })
  assert.ok(body.get('image'))
  assert.equal(body.get('description'), null)
  assert.equal(body.get('protein_context'), 'Mealworms')
  assert.equal(body.get('location_context'), 'Kenya')
})

test('text mode sends the description and no image, even if a file was chosen earlier', () => {
  const body = buildAnalysisForm({ mode: 'text', file: png, description: '  Pale larvae.  ', proteinContext: '', location: '' })
  assert.equal(body.get('image'), null)
  assert.equal(body.get('description'), 'Pale larvae.')
})

test('both mode sends image and description', () => {
  const body = buildAnalysisForm({ mode: 'both', file: png, description: 'Smells sour.', proteinContext: 'x', location: 'y' })
  assert.ok(body.get('image'))
  assert.equal(body.get('description'), 'Smells sour.')
})

test('custom protein names are sent unchanged', () => {
  for (const name of ['Mopane worms (Gonimbrasia belina)', 'My own fermented biomass', 'Ṣẹ̀kẹ̀ṣẹ̀kẹ̀ paste']) {
    const body = buildAnalysisForm({ mode: 'text', description: 'valid description here', proteinContext: name, location: '' })
    assert.equal(body.get('protein_context'), name)
  }
})

// ---------- network helpers (fetch is mocked) ----------

test('apiUrl resolves relative to the page, including forwarded paths', () => {
  assert.equal(apiUrl('analyze', 'http://localhost:8000/'), 'http://localhost:8000/api/analyze')
  assert.equal(apiUrl('analyze', 'https://x.example/ports/8010/'), 'https://x.example/ports/8010/api/analyze')
})

function fakeFetch(status, payload) {
  const calls = []
  const impl = async (url, init) => {
    calls.push({ url, init })
    return new Response(typeof payload === 'string' ? payload : JSON.stringify(payload), { status })
  }
  return { impl, calls }
}

test('postForm posts to the analyze endpoint and returns parsed JSON', async () => {
  const { impl, calls } = fakeFetch(200, { success: true, input_mode: 'text_only', analysis: {} })
  const body = buildAnalysisForm({ mode: 'text', description: 'valid description here', proteinContext: '', location: '' })
  const data = await postForm('analyze', body, { fetchImpl: impl })
  assert.equal(data.input_mode, 'text_only')
  assert.match(calls[0].url, /\/api\/analyze$/)
  assert.equal(calls[0].init.method, 'POST')
})

test('server error details become readable messages', async () => {
  await assert.rejects(readResponse(new Response(JSON.stringify({ detail: 'Description is too long.' }), { status: 400 })), /too long/)
  const validation = { detail: [{ msg: 'Field required' }] }
  await assert.rejects(readResponse(new Response(JSON.stringify(validation), { status: 422 })), /Field required/)
  await assert.rejects(readResponse(new Response('<html>502</html>', { status: 502 })), /unavailable right now \(HTTP 502\)/)
})

test('network failures give a friendly message and aborts pass through', async () => {
  const offline = async () => {
    throw new TypeError('fetch failed')
  }
  await assert.rejects(postForm('health', new FormData(), { fetchImpl: offline }), /Could not reach the ProteinAI server/)
  const aborted = async () => {
    throw Object.assign(new Error('x'), { name: 'AbortError' })
  }
  await assert.rejects(postForm('health', new FormData(), { fetchImpl: aborted }), err => err.name === 'AbortError')
})

test('apiUrl copes with a forwarded page opened without a trailing slash, a query string, or a file name', () => {
  assert.equal(apiUrl('analyze', 'https://x.example/ports/8010'), 'https://x.example/ports/8010/api/analyze')
  assert.equal(apiUrl('analyze', 'https://x.example/ports/8010/?a=1#top'), 'https://x.example/ports/8010/api/analyze')
  assert.equal(apiUrl('analyze', 'https://x.example/ports/8010/index.html'), 'https://x.example/ports/8010/api/analyze')
})

test('gateway errors explain what to do', () => {
  assert.match(gatewayMessage(504), /did not answer in time.*try again/i)
  assert.match(gatewayMessage(503), /unavailable/)
  assert.match(gatewayMessage(404), /latest version/)
  assert.match(gatewayMessage(500), /Unexpected server response \(HTTP 500\)/)
})
