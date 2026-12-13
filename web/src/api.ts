// Talking to the local server: typed calls, and one live connection shared by every screen.
import { useCallback, useEffect, useRef, useState } from 'react'

export type Tray = 'scam' | 'pay' | 'skills' | 'level' | 'other'
export type Tone = 'good' | 'care' | 'bad' | 'busy' | 'plain'

export interface Left {
  searches: number | null
  searches_max: number | null
  resumes: number | null
  resumes_max: number | null
}

export interface Boot {
  version: string
  web: boolean
  can_quit: boolean
  ready: boolean
  person: string
  theme: 'light' | 'dark' | 'system'
  calm: boolean
  ai_ok: boolean
  left: Left
  daily: { on: boolean; time: string }
  pro: {
    on: boolean
    name: string
    ui: boolean
    version: string
    on_sale: boolean
    buy_url: string
    error: string
  }
  searching: boolean
}

export interface Job {
  id: string
  title: string
  company: string
  place: string
  age: string
  source: string
  url: string
  fit: number | null
  reason: string
  pay: number | null
  ready: boolean
  tailoring: boolean
  kept: boolean
  care: boolean
  note: { tone: Tone; text: string }
}

export interface FullJob extends Job {
  skills: { both: string[]; new: string[]; yours: string[] }
  checks: { ok: boolean; text: string }[]
  know: string[]
  post: string[]
  can_check: boolean
  can_skip: boolean
}

export interface FeedItem {
  n: number
  title: string
  company: string
  verdict: Tray | 'pass'
  why: string
}

export interface Search {
  running: boolean
  stage?: 'gather' | 'read' | 'rank'
  seconds?: number
  checked?: number | null
  total?: number
  read?: number
  passed?: number
  waiting?: boolean
  trays?: Partial<Record<Tray, number>>
  feed?: FeedItem[]
}

export interface TakenOut {
  title: string
  company: string
  why: string
}

export interface Pay {
  min: number
  target: number
}

export interface JobsView {
  jobs: Job[]
  groups: { title: string; ids: string[] }[]
  last: {
    at: string
    checked: number | null
    notices: string[]
    error: string
    unread: number
  } | null
  taken_out: Record<Tray, TakenOut[]>
  search: Search
  left: Left
  pay: Pay
  ai: string
  sites: string[]
}

export type Row =
  | { kind: 'entry'; title: string; right: string; sub: string; subright: string }
  | { kind: 'bullet'; text: string; was?: string }
  | { kind: 'text'; text: string }

export interface Page {
  head: string[]
  sections: { title: string; rows: Row[] }[]
}

export interface ResumesView {
  master: { pdf: boolean }
  tailored: {
    id: string
    title: string
    company: string
    at: string
    pdf: boolean
    url: string
  }[]
  left: Left
}

export interface Service {
  id: string
  name: string
  note: string
  key_url: string
  needs_key: boolean
  model: string
}

export interface Look {
  terms: string[]
  places: string[]
  years: number
  min_pay: number
  target_pay: number
}

export interface SettingsView extends Look {
  sites: { id: string; name: string; on: boolean; risky: boolean; warned: boolean }[]
  ai: { id: string; name: string; model: string; connected: boolean }
  services: Service[]
  folder: string
  pro_until: string
}

export interface SetupView {
  file: string
  found: {
    name: string
    years: number | null
    skills: string[]
    places: string[]
    roles: string[]
    ideas: string[]
  } | null
  running: boolean
  stage: number
  error: string
  notes: string[]
  done: boolean
  services: Service[]
  ai_ok: boolean
  ready: boolean
}

export class CallError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: Record<string, string> = {},
    readonly limit = false,
  ) {
    super(message)
  }
}

let signedOut = () => {}
export const onSignedOut = (fn: () => void) => {
  signedOut = fn
}

export async function call<T = unknown>(
  path: string,
  body?: unknown,
  extra: RequestInit = {},
): Promise<T> {
  const raw = body instanceof Blob
  let response: Response
  try {
    response = await fetch('/api/' + path, {
      method: body === undefined ? 'GET' : 'POST',
      body: body === undefined ? undefined : raw ? body : JSON.stringify(body),
      ...extra,
      headers: { 'X-CV-Flow': '1', ...extra.headers },
    })
  } catch {
    throw new CallError('cv-flow is not answering. Is it still running?', 0)
  }
  const data = await response.json().catch(() => ({}))
  if (response.ok) return data as T
  if (response.status === 401) signedOut()
  throw new CallError(
    data.error ?? 'Something went wrong. Try again.',
    response.status,
    data.fields,
    data.limit,
  )
}

export const message = (error: unknown) => (error instanceof Error ? error.message : String(error))

// Live updates

type Heard = (search: Search | null) => void
const ears = new Set<Heard>()
let stream: EventSource | null = null

export function connect() {
  if (stream) return
  stream = new EventSource('/api/events')
  stream.addEventListener('changed', () => ears.forEach((e) => e(null)))
  stream.addEventListener('search', (e) => {
    const search = JSON.parse((e as MessageEvent).data) as Search
    ears.forEach((ear) => ear(search))
  })
  stream.onerror = () => {
    // The server refuses a signed-out page; the next call shows the sign-in screen.
    if (stream?.readyState === EventSource.CLOSED) {
      stream = null
      setTimeout(() => call('boot').then(connect, () => {}), 2000)
    }
  }
}

export function disconnect() {
  stream?.close()
  stream = null
}

export function useLive(heard: Heard) {
  const latest = useRef(heard)
  latest.current = heard
  useEffect(() => {
    const ear: Heard = (s) => latest.current(s)
    ears.add(ear)
    return () => {
      ears.delete(ear)
    }
  }, [])
}

/** Data for a screen. It is read again when something changes on the server. */
export function useData<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<CallError | null>(null)
  const turn = useRef(0)
  const load = useCallback(async () => {
    if (path === null) return
    const mine = ++turn.current
    try {
      const got = await call<T>(path)
      if (mine === turn.current) {
        setData(got)
        setError(null)
      }
    } catch (e) {
      if (mine === turn.current) setError(e as CallError)
    }
  }, [path])
  useEffect(() => {
    setData(null)
    setError(null)
    void load()
  }, [load])
  useLive((search) => {
    if (search === null) void load()
  })
  return { data, error, load, setData }
}

/** Runs an action once at a time, and keeps its error. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<CallError | null>(null)
  const run = useCallback(async (work: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await work()
      return true
    } catch (e) {
      setError(e instanceof CallError ? e : new CallError(message(e), 0))
      return false
    } finally {
      setBusy(false)
    }
  }, [])
  return { busy, error, run, clear: () => setError(null) }
}
