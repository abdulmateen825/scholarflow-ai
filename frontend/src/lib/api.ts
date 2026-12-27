export const API: string = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** Turns a failed response into one sentence that says what happened and what to do. */
function describe(status: number, detail: unknown): string {
  const text = typeof detail === 'string' ? detail : ''
  if (status === 401 || status === 403) return 'Google needs your permission again. Reconnect your account in Connections, then retry.'
  if (status === 404) return 'This item no longer exists. It may have been deleted.'
  if (status === 429) {
    const wait = text.match(/retry in (\d+)s/)
    return `The writing service is busy. Try again ${wait ? `in ${wait[1]} seconds` : 'in a minute'}.`
  }
  if (status === 422) return text || 'Some details are missing or too long. Check the form and try again.'
  if (status >= 400 && status < 500 && text) return text
  if (status === 502) return 'Google did not complete the request. Try again in a moment.'
  if (status === 503) return 'Google sign-in is not set up on this server yet.'
  return 'The server could not finish this request. Try again in a moment.'
}

async function failure(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null)
  return new ApiError(describe(response.status, body?.error?.message ?? body?.detail), response.status)
}

async function send(path: string, init?: RequestInit, timeout = 30_000): Promise<Response> {
  let response: Response
  try {
    response = await fetch(API + path, { ...init, signal: AbortSignal.timeout(timeout) })
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === 'TimeoutError'
    throw new ApiError(
      timedOut
        ? 'This is taking longer than usual. It may still finish, so reload in a minute before trying again.'
        : 'ScholarFlow cannot reach its server. Check that it is running, then try again.',
      0,
    )
  }
  if (!response.ok) throw await failure(response)
  return response
}

export async function api<T>(path: string, init?: RequestInit, timeout?: number): Promise<T> {
  const response = await send(`/api/v1${path}`, init, timeout)
  return response.status === 204 ? (undefined as T) : response.json()
}

export const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export function filesBody(files: Iterable<File>): RequestInit {
  const body = new FormData()
  for (const file of files) body.append('files', file)
  return { method: 'POST', body }
}

export async function download(path: string, filename: string): Promise<void> {
  const response = await send(`/api/v1${path}`, undefined, 60_000)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : 'Something went wrong. Try again.'
