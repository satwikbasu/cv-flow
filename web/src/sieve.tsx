// The sieve: posts come in on the left, pass five gates, and the good ones land on the right.
// Every slip that moves during a search is a real post.
import { motion, useReducedMotionConfig } from 'motion/react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { FeedItem, Search, Tray } from './api'
import { Count } from './ui'

export const TRAYS: { id: Tray; label: string }[] = [
  { id: 'scam', label: 'Likely scam' },
  { id: 'pay', label: 'Below your pay' },
  { id: 'skills', label: 'Skills you lack' },
  { id: 'level', label: 'Too senior' },
  { id: 'other', label: 'Not a match' },
]

const tilt = [-8, 6, -3, 4]
const MOST_AT_ONCE = 6

interface Flight {
  key: number
  verdict: FeedItem['verdict']
  delay: number
}

/** Turns the live feed into slips to fly: each post once, a few at a time. */
export function nextFlights(feed: FeedItem[], last: number): { flights: Flight[]; last: number } {
  const fresh = feed.filter((f) => f.n > last)
  return {
    flights: fresh.slice(-MOST_AT_ONCE).map((f, i) => ({ key: f.n, verdict: f.verdict, delay: i * 0.14 })),
    last: fresh.length ? fresh[fresh.length - 1].n : last,
  }
}

export function Sieve({ counts, checked, kept, live, faded, open, onOpen, label = 'For you', paused }: {
  counts: Partial<Record<Tray, number>>
  checked: number | null
  kept: number | null
  live?: Search
  faded?: boolean
  open?: Tray | null
  onOpen?: (tray: Tray) => void
  label?: string
  paused?: boolean
}) {
  const calm = useReducedMotionConfig()
  const box = useRef<HTMLDivElement>(null)
  const seen = useRef(-1)
  const [flights, setFlights] = useState<Flight[]>([])
  const feed = live?.feed

  useEffect(() => {
    if (!feed) {
      seen.current = -1
      setFlights([])
      return
    }
    if (seen.current < 0) {
      // Opened in the middle of a search: do not replay what already happened.
      seen.current = feed.length > 8 ? feed[feed.length - 1].n : 0
    }
    const next = nextFlights(feed, seen.current)
    seen.current = next.last
    if (next.flights.length && !calm) setFlights((now) => [...now, ...next.flights].slice(-14))
  }, [feed, calm])

  const spot = (verdict: Flight['verdict']) => {
    const el = box.current?.querySelector<HTMLElement>(`[data-spot="${verdict}"]`)
    return el ? el.offsetLeft + (verdict === 'pass' ? 8 : el.offsetWidth / 2 - 14) : 0
  }

  return (
    <div ref={box} className="sieve">
      <div className={`wire ${faded ? 'fade' : ''}`} aria-hidden="true" />
      <div className={`intake ${faded ? 'fade' : ''}`}>
        <div className="pile" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <div key={i} className="paperlet" style={{ left: 4 + i * 10, top: 18 + (i % 2) * 4, rotate: `${[-8, 5, 0][i]}deg` }} />
          ))}
          {live?.stage === 'gather' && !calm && (
            <motion.div className="paperlet" style={{ left: 22 }}
              animate={{ y: [-26, 20], opacity: [0, 1, 1], rotate: [10, 0] }}
              transition={{ duration: 0.9, repeat: Infinity, repeatDelay: 0.35, ease: [0.4, 0, 0.4, 1] }} />
          )}
        </div>
        <div className="small muted" style={{ marginTop: 10 }}>
          <strong className="big-n">{checked === null ? (live ? '·' : 0) : <Count to={checked} />}</strong>
          posts in
        </div>
      </div>
      {TRAYS.map((t) => {
        const n = counts[t.id] ?? 0
        const inside = (
          <>
            <span className="bars" aria-hidden="true">{[0, 1, 2, 3, 4, 5].map((i) => <i key={i} />)}</span>
            <span className="tray" aria-hidden="true">
              {Array.from({ length: Math.min(3, n) }, (_, i) => (
                <motion.i key={i} className={`s-${t.id}`} style={{ left: `${24 + i * 20}%` }}
                  initial={{ opacity: 0, y: -14, rotate: 0 }} animate={{ opacity: 1, y: 0, rotate: tilt[i] }}
                  transition={{ type: 'spring', stiffness: 420, damping: 22, delay: live ? 0.5 : i * 0.06 }} />
              ))}
            </span>
            <span className="count"><strong>{n || (live || faded ? '·' : 0)}</strong><span>{t.label}</span></span>
          </>
        )
        const className = `gate ${t.id} ${live ? 'on' : ''} ${faded ? 'fade' : ''}`
        return onOpen && n > 0 ? (
          <button key={t.id} type="button" data-spot={t.id} className={className} aria-pressed={open === t.id}
            aria-label={`${t.label}, ${n}. Show them`} onClick={() => onOpen(t.id)}>{inside}</button>
        ) : (
          <div key={t.id} data-spot={t.id} className={className}>{inside}</div>
        )
      })}
      <div data-spot="pass" className={`foryou ${paused ? 'paused' : ''}`}>
        <span className="label">{label}</span>
        <div className="row between" style={{ alignItems: 'flex-end' }}>
          <motion.span key={live ? live.passed : 'still'} className="n" initial={live ? { scale: 1.12 } : false}
            animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 500, damping: 20 }}>
            {kept === null ? '–' : live ? kept || '·' : <Count to={kept} />}
          </motion.span>
          <span className="lines" aria-hidden="true">
            {Array.from({ length: Math.min(5, kept ?? 0) }, (_, i) => (
              <motion.i key={i} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 0.35 + i * 0.14, x: 0 }} />
            ))}
          </span>
        </div>
      </div>
      {live?.stage === 'read' && !calm && (
        <motion.div key={live.read} className="slip fly reading" aria-hidden="true"
          initial={{ x: 34, opacity: 0 }} animate={{ x: [34, 84], y: [0, -2, 0], opacity: 1 }}
          transition={{ x: { duration: 0.6, ease: 'easeOut' }, y: { duration: 1.6, repeat: Infinity } }} />
      )}
      {flights.map((f) => {
        const x = spot(f.verdict)
        const pass = f.verdict === 'pass'
        const seconds = 0.45 + x / 900
        return (
          <motion.div key={f.key} className="slip fly" aria-hidden="true"
            initial={{ x: 84, y: 0, opacity: 0, rotate: 0 }}
            animate={pass
              ? { x, opacity: [0, 1, 1, 0] }
              : { x: [84, x, x + 6], y: [0, 0, 70], rotate: [0, 0, 16], opacity: [0, 1, 0] }}
            transition={pass
              ? { duration: seconds + 0.2, delay: f.delay, ease: [0.3, 0, 0.3, 1] }
              : { duration: seconds + 0.4, delay: f.delay, times: [0, 0.62, 1], ease: ['easeInOut', [0.5, 0, 0.9, 0.5]] }}
            onAnimationComplete={() => setFlights((now) => now.filter((o) => o.key !== f.key))} />
        )
      })}
    </div>
  )
}

export function SievePanel({ title, sub, actions, children, progress }: {
  title: ReactNode
  sub?: ReactNode
  actions?: ReactNode
  children: ReactNode
  progress?: number
}) {
  return (
    <section className="panel sieve-panel">
      <div className="row between wrap" style={{ alignItems: 'flex-start', gap: 16 }}>
        <div className="stack grow" style={{ gap: 6, flexBasis: 320 }}>
          <motion.h1 key={String(title)} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>{title}</motion.h1>
          {sub && <p className="muted">{sub}</p>}
        </div>
        {actions && <div className="row wrap actions">{actions}</div>}
      </div>
      {children}
      {progress !== undefined && (
        <div className="progress" role="progressbar" aria-label="Search" aria-valuenow={Math.round(progress * 100)}
          aria-valuemin={0} aria-valuemax={100}>
          <motion.i initial={false} animate={{ scaleX: progress }} transition={{ duration: 0.5 }} />
        </div>
      )}
    </section>
  )
}
