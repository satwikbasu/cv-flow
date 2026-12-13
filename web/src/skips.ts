// "Not for me" with undo. The job disappears at once; the server is told a little later.
import { useSyncExternalStore } from 'react'
import { call, message } from './api'
import { toast } from './ui'

const WAIT = 6000
const waiting = new Map<string, ReturnType<typeof setTimeout>>()
let hidden: ReadonlySet<string> = new Set()
const watchers = new Set<() => void>()

function show(next: Iterable<string>) {
  hidden = new Set(next)
  watchers.forEach((w) => w())
}

export const useHidden = () =>
  useSyncExternalStore(
    (w) => (watchers.add(w), () => watchers.delete(w)),
    () => hidden,
  )

const path = (id: string) => `jobs/${encodeURIComponent(id)}/skip`

async function commit(id: string) {
  clearTimeout(waiting.get(id))
  waiting.delete(id)
  try {
    await call(path(id), {}, { keepalive: true })
  } catch (e) {
    show([...hidden].filter((h) => h !== id))
    toast(message(e))
  }
}

export function undoSkip(id: string): boolean {
  if (!waiting.has(id)) return false
  clearTimeout(waiting.get(id))
  waiting.delete(id)
  show([...hidden].filter((h) => h !== id))
  return true
}

export function skip(id: string, quiet = false) {
  show([...hidden, id])
  waiting.set(id, setTimeout(() => void commit(id), WAIT))
  if (!quiet) toast('Taken off your shortlist', () => undoSkip(id), WAIT - 200)
}

// Closing the window settles what is still waiting.
window.addEventListener('pagehide', () => [...waiting.keys()].forEach((id) => void commit(id)))
