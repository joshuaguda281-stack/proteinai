// A tiny hash router. Hash routes work behind any path prefix (such as /ports/8010/) and need no server support.
export const ROUTES = ['analyse', 'guide', 'shop', 'dashboard', 'farm', 'plans', 'account', 'about']
export const DEFAULT_ROUTE = 'analyse'

// "#/shop/3f2a..." -> { name: 'shop', param: '3f2a...' }. Unknown routes fall back to the default.
export function parseRoute(hash) {
  const [name, param] = String(hash ?? '').replace(/^#\/?/, '').split(/[?]/)[0].split('/')
  return ROUTES.includes(name) ? { name, param: param ? decodeURIComponent(param) : null } : { name: DEFAULT_ROUTE, param: null }
}

export function parseHash(hash) {
  return parseRoute(hash).name
}

export function routeHref(route, param) {
  return param ? `#/${route}/${encodeURIComponent(param)}` : `#/${route}`
}
