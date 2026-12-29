// The only file that calls fetch. Everything else uses these functions.

const TOKEN_KEY = 'travelsync.token'
export const SESSION_EXPIRED = 'travelsync:session-expired'

// sessionStorage belongs to one browser tab: a reload keeps the login, closing the tab ends it.
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

async function request(method, path, body) {
  const headers = {}
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  const isForm = body instanceof URLSearchParams
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'

  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined || isForm ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('Cannot reach the server. Check your connection and try again.', 0)
  }

  const data = await readJson(response)
  if (response.ok) return data
  if (response.status === 401 && token && token === tokenStore.get()) {
    tokenStore.clear()
    window.dispatchEvent(new Event(SESSION_EXPIRED))
  }
  throw new ApiError(errorMessage(data, response.status), response.status)
}

async function readJson(response) {
  try {
    return await response.json()
  } catch {
    return null // for example 204 No Content, or an error page from the proxy
  }
}

/** FastAPI sends a text for business errors and a list for invalid input. */
export function errorMessage(data, status) {
  if (typeof data?.detail === 'string') return data.detail
  if (Array.isArray(data?.detail)) {
    return data.detail
      .map(({ loc, msg }) => {
        const field = loc
          ?.slice(1)
          .filter((part) => typeof part === 'string')
          .at(-1)
        const text = msg.replace(/^Value error, /, '')
        return field ? `${field.replaceAll('_', ' ')}: ${text}` : text
      })
      .join('. ')
  }
  if (status >= 500) return 'The server is not available. Try again in a moment.'
  return `The request failed (${status}).`
}

export const api = {
  get: (path) => request('GET', path),
  post: (path, body) => request('POST', path, body),
  put: (path, body) => request('PUT', path, body),
  patch: (path, body) => request('PATCH', path, body),
  delete: (path) => request('DELETE', path),
}
