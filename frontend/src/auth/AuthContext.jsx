import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { requestJson, setTokenProvider } from '../api'

// The access token lives only in memory. The refresh token is an HttpOnly cookie that scripts cannot read.
// Signing in is optional: the analysis tools work without it.

export const AuthContext = createContext({
  status: 'signedOut', // loading | signedOut | signedIn
  user: null,
  signIn: async () => {},
  register: async () => {},
  signOut: async () => {},
  api: async () => {
    throw new Error('Not signed in')
  },
})

// The server sets this readable, secret-free cookie next to the HttpOnly refresh cookie. Without it there is no
// session to restore, so a first-time visitor makes no request and sees no error.
export function hasSessionMarker(cookieString = typeof document !== 'undefined' ? document.cookie : '') {
  return /(?:^|;\s*)proteinai_has_session=1(?:;|$)/.test(cookieString)
}

// One refresh at a time, so a page that mounts twice cannot send the same cookie twice.
let refreshInFlight = null
export function refreshSession(fetchImpl) {
  if (!refreshInFlight) {
    refreshInFlight = requestJson('POST', 'v1/auth/refresh', undefined, { auth: false, fetchImpl }).finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: 'loading', user: null })
  const tokenRef = useRef(null)
  const timerRef = useRef(null)

  const applySession = useCallback(data => {
    tokenRef.current = data.access_token
    setState({ status: 'signedIn', user: data.user })
    clearTimeout(timerRef.current)
    // Renew a minute before the access token expires.
    const wait = Math.max(30_000, new Date(data.expires_at).getTime() - Date.now() - 60_000)
    timerRef.current = setTimeout(() => {
      refreshSession().then(applySession).catch(() => endSession())
    }, wait)
  }, [])

  const endSession = useCallback(() => {
    tokenRef.current = null
    clearTimeout(timerRef.current)
    setState({ status: 'signedOut', user: null })
  }, [])

  useEffect(() => {
    setTokenProvider(() => tokenRef.current)
    let active = true
    if (!hasSessionMarker()) {
      endSession()
      return () => {
        active = false
      }
    }
    refreshSession()
      .then(data => active && applySession(data))
      .catch(() => active && endSession())
    return () => {
      active = false
      clearTimeout(timerRef.current)
    }
  }, [applySession, endSession])

  const signIn = useCallback(async (email, password) => applySession(await requestJson('POST', 'v1/auth/login', { email, password }, { auth: false })), [applySession])

  const register = useCallback(
    async fields => applySession(await requestJson('POST', 'v1/auth/register', fields, { auth: false })),
    [applySession]
  )

  // The page signs out locally even if the server cannot be reached, so a person is never stuck signed in on screen.
  const signOut = useCallback(async () => {
    try {
      await requestJson('POST', 'v1/auth/logout', undefined, { auth: false })
    } catch {
      /* the cookie is cleared by the server when it can be reached; the session also expires on its own */
    } finally {
      endSession()
    }
  }, [endSession])

  // An API call that signs in again once, quietly, if the access token has just expired.
  const api = useCallback(
    async (method, endpoint, body) => {
      try {
        return await requestJson(method, endpoint, body)
      } catch (err) {
        if (err?.status !== 401) throw err
        applySession(await refreshSession())
        return requestJson(method, endpoint, body)
      }
    },
    [applySession]
  )

  const value = useMemo(() => ({ ...state, signIn, register, signOut, api }), [state, signIn, register, signOut, api])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
