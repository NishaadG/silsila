import type { Town } from './types'

const BASE = import.meta.env.VITE_API ?? ''

async function call(path: string, body?: unknown, method = 'POST'): Promise<Town> {
  let answer: Response
  try {
    answer = await fetch(`${BASE}/api/try${path}`, {
      method,
      headers: body ? { 'content-type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('No connection. Check your internet and try again.')
  }
  if (!answer.ok) {
    const problem = await answer.json().catch(() => null)
    const detail = typeof problem?.detail === 'string' ? problem.detail : 'That did not work. Try again.'
    throw Object.assign(new Error(detail), { status: answer.status })
  }
  return answer.json()
}

export const api = {
  start: (city?: string) => call('', city ? { city } : undefined),
  look: (id: string) => call(`/${id}`, undefined, 'GET'),
  say: (id: string, text: string) => call(`/${id}/say`, { text }),
  step: (id: string) => call(`/${id}/step`),
  drop: (id: string, who: string) => call(`/${id}/drop`, { who }),
  wait: (id: string, minutes: number) => call(`/${id}/wait`, { minutes }),
  cold: (id: string) => call(`/${id}/cold`),
}
