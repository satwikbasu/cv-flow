// Addresses inside the app, without a library.
import { type AnchorHTMLAttributes, useSyncExternalStore } from 'react'

const watchers = new Set<() => void>()
const tell = () => watchers.forEach((w) => w())
window.addEventListener('popstate', tell)

export function go(path: string, replace = false) {
  if (path === location.pathname + location.search) return
  history[replace ? 'replaceState' : 'pushState'](null, '', path)
  window.scrollTo(0, 0)
  tell()
}

export const usePath = () =>
  useSyncExternalStore(
    (w) => (watchers.add(w), () => watchers.delete(w)),
    () => location.pathname,
  )

export function Link({ to, onClick, ...rest }: { to: string } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a href={to} {...rest} onClick={(e) => {
      onClick?.(e)
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return
      e.preventDefault()
      go(to)
    }} />
  )
}

export const jobPath = (id: string) => `/job/${encodeURIComponent(id)}`
