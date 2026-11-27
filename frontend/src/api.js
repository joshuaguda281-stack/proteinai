// API helpers. Kept free of React and DOM globals so they can be unit-tested with plain Node.

export const LIMITS = {
  imageBytes: 8 * 1024 * 1024,
  description: 4000,
  descriptionMinTextOnly: 10,
  context: 200,
  question: 2000,
}

export const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']

// The three ways to run an analysis.
export const MODES = {
  image: { includesImage: true, includesText: false },
  text: { includesImage: false, includesText: true },
  both: { includesImage: true, includesText: true },
}

// API requests use the URL the app is served from, so they also work behind a forwarded path
// such as /ports/8010/. A page opened as /ports/8010 (no trailing slash) is treated as a folder,
// otherwise "./api/" would resolve one level too high and miss the backend.
export function apiUrl(endpoint, base) {
  const page = new URL(base ?? (typeof window !== 'undefined' ? window.location.href : 'http://localhost/'))
  page.search = ''
  page.hash = ''
  const lastSegment = page.pathname.split('/').pop()
  if (lastSegment && !lastSegment.includes('.')) page.pathname += '/'
  return new URL(endpoint, new URL('./api/', page)).toString()
}

// Returns an error message, or '' when the input can be submitted.
export function validateAnalysisInput({ mode, file, description }) {
  const rule = MODES[mode]
  if (!rule) return 'Choose how you want to describe your sample.'
  const text = (description ?? '').trim()

  if (rule.includesImage && !file) return 'Add a photograph of the sample first.'
  if (file) {
    if (!IMAGE_TYPES.includes(file.type)) return 'Please choose a JPEG, PNG, WebP or GIF image.'
    if (file.size > LIMITS.imageBytes) return 'Your image must be smaller than 8 MB.'
  }
  if (rule.includesText) {
    if (!text) return 'Write a short description of the sample or your concern.'
    if (mode === 'text' && text.length < LIMITS.descriptionMinTextOnly) {
      return `Please write at least ${LIMITS.descriptionMinTextOnly} characters so the description is useful.`
    }
    if (text.length > LIMITS.description) {
      return `Please keep the description under ${LIMITS.description} characters.`
    }
  }
  return ''
}

// Only the fields that belong to the chosen mode are sent.
export function buildAnalysisForm({ mode, file, description, proteinContext, location }) {
  const rule = MODES[mode]
  const body = new FormData()
  if (rule.includesImage && file) body.append('image', file)
  if (rule.includesText) body.append('description', (description ?? '').trim())
  body.append('protein_context', (proteinContext ?? '').trim())
  body.append('location_context', (location ?? '').trim())
  return body
}

// Proxy and gateway errors return HTML, not JSON. Explain what they usually mean.
export function gatewayMessage(status) {
  if (status === 504 || status === 408) {
    return `The server did not answer in time (HTTP ${status}). The analysis service may be busy or restarting. Please wait a moment and try again.`
  }
  if (status === 502 || status === 503) {
    return `The analysis service is unavailable right now (HTTP ${status}). It may be restarting. Please try again shortly.`
  }
  if (status === 404) {
    return 'The analysis service could not be found (HTTP 404). Check that the backend is running the latest version.'
  }
  return `Unexpected server response (HTTP ${status}). Check the API URL and backend.`
}

export async function readResponse(response) {
  const text = await response.text()
  let data
  try {
    data = JSON.parse(text)
  } catch {
    const error = new Error(gatewayMessage(response.status))
    error.status = response.status
    throw error
  }
  if (!response.ok) {
    const detail = data.detail ?? data.message ?? data
    const error = new Error(
      typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map(d => d.msg).join('; ') : JSON.stringify(detail)
    )
    error.status = response.status
    throw error
  }
  return data
}

// Set by the sign-in provider. Returns the in-memory access token, or null when signed out.
let tokenProvider = () => null
export function setTokenProvider(fn) {
  tokenProvider = typeof fn === 'function' ? fn : () => null
}

function authHeaders(auth) {
  const token = auth ? tokenProvider() : null
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function send(endpoint, init, { fetchImpl = fetch } = {}) {
  try {
    return await fetchImpl(apiUrl(endpoint), init)
  } catch (err) {
    if (err?.name === 'AbortError') throw err
    throw new Error('Could not reach the ProteinAI server. Check your connection and try again.')
  }
}

// Form posts (image analysis, Farmer Guide). The token is attached when signed in, so runs link to the account
// and the higher signed-in limits apply. Anonymous use still works.
export async function postForm(endpoint, body, { signal, fetchImpl = fetch } = {}) {
  const response = await send(endpoint, { method: 'POST', body, signal, headers: authHeaders(true) }, { fetchImpl })
  return readResponse(response)
}

// JSON requests for accounts and farms. Returns null for 204 responses.
export async function requestJson(method, endpoint, body, { signal, fetchImpl = fetch, auth = true } = {}) {
  const headers = { Accept: 'application/json', ...authHeaders(auth) }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await send(
    endpoint,
    { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal, credentials: 'same-origin' },
    { fetchImpl }
  )
  if (response.status === 204) return null
  return readResponse(response)
}
