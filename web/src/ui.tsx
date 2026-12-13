// The shared parts every screen is made of.
import { animate, AnimatePresence, motion, useReducedMotionConfig } from 'motion/react'
import {
  type ButtonHTMLAttributes,
  type ReactNode,
  useEffect,
  useId,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react'
import type { Left, Pay } from './api'
import { lakh, plural } from './words'

export const soft = { type: 'spring', stiffness: 320, damping: 30 } as const
export const settle = { type: 'spring', stiffness: 220, damping: 26 } as const
export const rise = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  transition: soft,
}
/** For lists: each item a little later than the one before. */
export const riseAt = (i: number) => ({ ...rise, transition: { ...soft, delay: Math.min(i, 8) * 0.05 } })

const paths = {
  find: 'M2 4h12M4 8h8M6 12h4',
  back: 'M10 3L5 8l5 5',
  next: 'M6 3l5 5-5 5',
  go: 'M3 8h9M8.5 4L12.5 8l-4 4',
  out: 'M6 3h7v7M13 3L5 11',
  x: 'M4 4l8 8M12 4l-8 8',
  ok: 'M3.5 8.5l3 3L12.5 5',
  plus: 'M8 3v10M3 8h10',
  care: 'M8 4.5v4.2M8 11.6h.01',
  down: 'M3.5 6l4.5 4.5L12.5 6',
  save: 'M8 2.5v8M4.5 7.5L8 11l3.5-3.5M3 13.5h10',
  lock: 'M4 7.5h8v6H4zM5.5 7.5V5a2.5 2.5 0 015 0v2.5',
  file: 'M4 1.8h5L12.5 5v9.2H4zM9 1.8V5h3.5M6 8.2h4.5M6 10.8h3',
  board: 'M2.5 2.5h3v11h-3zM6.7 2.5h3v7h-3zM10.9 2.5h3v9h-3z',
  gear: 'M8 5.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5zM8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M12.6 3.4l-1.4 1.4M4.8 11.2l-1.4 1.4',
  key: 'M10.5 2a3.5 3.5 0 00-3.3 4.7L2 12v2h2.5v-1.5H6V11h1.5l1.3-1.3A3.5 3.5 0 1010.5 2zM11 5h.01',
  ask: 'M2.5 3h11v8h-6L4.5 13.5V11h-2z',
  look: 'M7 2.5a4.5 4.5 0 100 9 4.5 4.5 0 000-9zM10.5 10.5l3 3',
  share: 'M3 13l.8-2.6A5.6 5.6 0 118 13.6a5.6 5.6 0 01-2.6-.7z',
  eye: 'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8zM8 6a2 2 0 100 4 2 2 0 000-4z',
} as const
export type IconName = keyof typeof paths

export const Icon = ({ name, size = 16 }: { name: IconName; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true">
    <path d={paths[name]} fill="none" stroke="currentColor" strokeWidth="1.6"
      strokeLinecap="round" strokeLinejoin="round" />
  </svg>
)

export const Spinner = ({ size = 16 }: { size?: number }) => (
  <svg className="spin" width={size} height={size} viewBox="0 0 16 16" aria-hidden="true">
    <path d="M8 2a6 6 0 016 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
  </svg>
)

export const Logo = ({ size = 28 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true" fill="none"
    strokeWidth="2.2" strokeLinecap="round">
    <path d="M3 8h22M3 14h9M3 20h5M20 17h5" stroke="currentColor" />
    <path d="M16 11v12" stroke="var(--accent)" />
  </svg>
)

type Look = 'accent' | 'strong' | 'bare' | 'done' | 'danger' | ''
interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: Look
  busy?: boolean
  icon?: IconName
  big?: boolean
}
export const Button = ({ look = '', busy, icon, big, children, className = '', ...rest }: ButtonProps) => (
  <button type="button" className={`btn ${look} ${big ? 'big' : ''} ${className}`}
    aria-busy={busy || undefined} disabled={busy || rest.disabled} {...rest}>
    {busy ? <Spinner /> : icon && <Icon name={icon} />}
    {children}
  </button>
)

/** A link to another website. It opens in the browser. */
export const Out = ({ href, children, className = 'btn', look = '' }: {
  href: string
  children: ReactNode
  className?: string
  look?: Look
}) =>
  /^https?:\/\//.test(href) ? (
    <a className={`${className} ${look}`} href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ) : null

export const Toggle = ({ on, onChange, children, disabled }: {
  on: boolean
  onChange: (on: boolean) => void
  children: ReactNode
  disabled?: boolean
}) => (
  <button type="button" role="switch" aria-checked={on} className="toggle" disabled={disabled}
    onClick={() => onChange(!on)}>
    <span className="grow">{children}</span>
    <span className="switch" aria-hidden="true" />
  </button>
)

/** A number that counts up to its value. */
export function Count({ to }: { to: number }) {
  const calm = useReducedMotionConfig()
  const [shown, setShown] = useState(calm ? to : 0)
  const last = useRef(0)
  useEffect(() => {
    if (calm) {
      setShown(to)
      return
    }
    const run = animate(last.current, to, {
      duration: 0.7,
      ease: [0.2, 0.8, 0.2, 1],
      onUpdate: (v) => setShown(Math.round(v)),
    })
    last.current = to
    return () => run.stop()
  }, [to, calm])
  return <>{shown}</>
}

/** How well a job fits, as a ring. */
export function Ring({ fit, size, hot, word }: {
  fit: number | null
  size: number
  hot?: boolean
  word?: string
}) {
  const r = 42
  return (
    <div className={`ring ${hot ? 'hot' : ''}`} role="img" style={{ width: size, height: size }}
      aria-label={fit === null ? 'Fit not scored' : `Fit ${fit} out of 100`}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r={r} strokeWidth={size < 60 ? 10 : 8} />
        {fit !== null && (
          <motion.circle cx="50" cy="50" r={r} strokeWidth={size < 60 ? 10 : 8}
            initial={{ pathLength: 0 }} animate={{ pathLength: fit / 100 }}
            transition={{ duration: 0.7, ease: [0.2, 0.8, 0.2, 1] }} />
        )}
      </svg>
      <span style={{ fontSize: size * 0.31 }} aria-hidden="true">
        {fit === null ? '–' : <Count to={fit} />}
        {word && <small>{word}</small>}
      </span>
    </div>
  )
}

/** Where a job's pay sits, with the person's own range in green. */
export function PayLine({ pay, range, top }: { pay: number | null; range: Pay; top: number }) {
  const at = (n: number) => Math.min(100, (n / top) * 100)
  return (
    <div className={`payline ${pay ? '' : 'none'}`} aria-hidden="true">
      <i style={{ left: `${at(range.min)}%`, width: `${Math.max(0, at(range.target) - at(range.min))}%` }} />
      {pay ? <motion.b initial={{ left: 0 }} animate={{ left: `${at(pay)}%` }} transition={settle} /> : null}
    </div>
  )
}

export function Allowance({ left, kind }: { left: Left; kind?: 'resumes' }) {
  const { searches, searches_max, resumes, resumes_max } = left
  if (searches === null || searches_max === null || resumes === null || resumes_max === null)
    return <span className="small">No daily limits</span>
  const marks = (n: number, max: number) =>
    Array.from({ length: max }, (_, i) => <i key={i} className={i < n ? '' : 'used'} />)
  return (
    <div className="left">
      {!kind && (
        <>
          <span className="discs" aria-hidden="true">{marks(searches, searches_max)}</span>
          <span style={{ marginRight: 'auto' }}>{plural(searches, 'search', 'searches')}</span>
        </>
      )}
      <span className="bars5" aria-hidden="true">{marks(resumes, resumes_max)}</span>
      <span>{plural(resumes, 'résumé')}{kind ? ' left today' : ''}</span>
    </div>
  )
}

export const Bones = ({ heights }: { heights: number[] }) => (
  <div className="stack" style={{ gap: 12 }} role="status" aria-label="Loading">
    {heights.map((h, i) => <div key={i} className="bone" style={{ height: h }} />)}
  </div>
)

export function Trouble({ text, again }: { text: string; again?: () => void }) {
  return (
    <div className="note bad" role="alert">
      <span className="grow">{text}</span>
      {again && <Button onClick={again}>Try again</Button>}
    </div>
  )
}

// Short messages at the bottom of the screen

interface Toast {
  id: number
  text: string
  undo?: () => void
}
let toasts: Toast[] = []
const watchers = new Set<() => void>()
const setToasts = (next: Toast[]) => {
  toasts = next
  watchers.forEach((w) => w())
}
let counter = 0

export function toast(text: string, undo?: () => void, ms = undo ? 6000 : 3500) {
  const id = ++counter
  setToasts([...toasts.slice(-2), { id, text, undo }])
  setTimeout(() => setToasts(toasts.filter((t) => t.id !== id)), ms)
}

export function Toasts() {
  const list = useSyncExternalStore(
    (w) => (watchers.add(w), () => watchers.delete(w)),
    () => toasts,
  )
  return (
    <div className="toasts" role="status" aria-live="polite">
      <AnimatePresence>
        {list.map((t) => (
          <motion.div key={t.id} layout className="toast" initial={{ opacity: 0, y: 20, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} transition={soft}>
            <span>{t.text}</span>
            {t.undo && (
              <Button onClick={() => {
                t.undo?.()
                setToasts(toasts.filter((x) => x.id !== t.id))
              }}>Undo</Button>
            )}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}

export async function copyText(text: string, said = 'Copied') {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    // Plain http pages have no clipboard access; this old way still works there.
    const area = document.createElement('textarea')
    area.value = text
    document.body.append(area)
    area.select()
    document.execCommand('copy')
    area.remove()
  }
  toast(said)
}

/** A box over the page. Escape or a click outside closes it, and focus stays inside. */
export function Over({ label, onClose, children, high }: {
  label: string
  onClose: () => void
  children: ReactNode
  high?: boolean
}) {
  const box = useRef<HTMLDivElement>(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    const items = () => [
      ...(box.current?.querySelectorAll<HTMLElement>(
        'button:not(:disabled), a[href], input, textarea, select') ?? []),
    ]
    ;(box.current?.querySelector<HTMLElement>('[data-first]') ?? items()[0])?.focus()
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        close.current()
      }
      if (e.key !== 'Tab') return
      const all = items()
      const edge = e.shiftKey ? all[0] : all[all.length - 1]
      if (document.activeElement === edge || !box.current?.contains(document.activeElement)) {
        e.preventDefault()
        ;(e.shiftKey ? all[all.length - 1] : all[0])?.focus()
      }
    }
    window.addEventListener('keydown', key, true)
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', key, true)
      document.body.style.overflow = ''
      before?.focus()
    }
  }, [])
  return (
    <motion.div className={`veil ${high ? 'high' : ''}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }}
      exit={{ opacity: 0 }} transition={{ duration: 0.15 }}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <motion.div ref={box} role="dialog" aria-modal="true" aria-label={label}
        style={{ width: '100%', display: 'grid', justifyItems: 'center' }}
        onMouseDown={(e) => e.target === e.currentTarget && onClose()}
        initial={{ y: 18, scale: 0.98 }} animate={{ y: 0, scale: 1 }} transition={soft}>
        {children}
      </motion.div>
    </motion.div>
  )
}

export function Confirm({ title, children, yes, onYes, onClose, word, busy, error }: {
  title: string
  children: ReactNode
  yes: string
  onYes: () => void
  onClose: () => void
  word?: string
  busy?: boolean
  error?: string
}) {
  const [typed, setTyped] = useState('')
  const id = useId()
  return (
    <Over label={title} onClose={onClose}>
      <form className="dialog" onSubmit={(e) => {
        e.preventDefault()
        onYes()
      }}>
        <h2>{title}</h2>
        <div className="stack" style={{ gap: 10, color: 'var(--ink2)' }}>{children}</div>
        {word && (
          <div className="field">
            <label htmlFor={id}>Type {word} to confirm</label>
            <input id={id} className="input" value={typed} autoComplete="off" data-first
              onChange={(e) => setTyped(e.target.value)} />
          </div>
        )}
        {error && <p className="wrong" role="alert">{error}</p>}
        <div className="row" style={{ justifyContent: 'flex-end' }}>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" look={word ? 'accent' : 'strong'} busy={busy}
            disabled={!!word && typed.trim().toLowerCase() !== word}>{yes}</Button>
        </div>
      </form>
    </Over>
  )
}

export const payScaleWords = (range: Pay) =>
  range.min && range.target
    ? `Your range ${lakh(range.min).replace(' lakh', '')} to ${lakh(range.target)}`
    : range.target ? `You hope for ${lakh(range.target)}` : 'You set no pay range'
