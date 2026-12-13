// The shortlist one card at a time: drag it, press an arrow key, or use the buttons.
import { AnimatePresence, motion, useMotionValue, useTransform } from 'motion/react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { call, type Job, type JobsView, useData } from './api'
import { Safe, tailor } from './jobs'
import { jobPath, Link } from './nav'
import { skip, undoSkip } from './skips'
import { Bones, Button, Icon, PayLine, Ring, settle, toast, Trouble } from './ui'
import { plural, scaleTop } from './words'

type Way = 'keep' | 'tailor' | 'skip'
const exits = { keep: { x: 700, y: 0, rotate: 14 }, tailor: { x: 0, y: -640, rotate: 0 }, skip: { x: -700, y: 0, rotate: -14 } }

function Card({ job, view, top, onWay }: { job: Job; view: JobsView; top: number; onWay: (way: Way) => void }) {
  const x = useMotionValue(0)
  const y = useMotionValue(0)
  const rotate = useTransform(x, [-260, 260], [-9, 9])
  const keepHint = useTransform(x, [40, 140], [0, 1])
  const skipHint = useTransform(x, [-140, -40], [1, 0])
  return (
    <motion.article className="tcard" style={{ x, y, rotate }} drag dragSnapToOrigin dragElastic={0.7}
      dragConstraints={{ left: 0, right: 0, top: 0, bottom: 0 }} aria-label={`${job.title}, ${job.company}`}
      initial={{ scale: 0.95, y: 18, opacity: 0 }} animate={{ scale: 1, y: 0, opacity: 1 }}
      variants={{ leave: (way: Way) => ({ ...exits[way], opacity: 0, transition: { duration: 0.32 } }) }}
      exit="leave" transition={settle}
      onDragEnd={(_, { offset, velocity }) => {
        if (offset.y < -130 && Math.abs(offset.x) < 130) onWay('tailor')
        else if (offset.x > 130 || velocity.x > 700) onWay('keep')
        else if (offset.x < -130 || velocity.x < -700) onWay('skip')
      }}>
      <motion.span className="label t-good" style={{ position: 'absolute', top: 14, left: 32, opacity: keepHint }} aria-hidden="true">Keep</motion.span>
      <motion.span className="label t-bad" style={{ position: 'absolute', top: 14, right: 32, opacity: skipHint }} aria-hidden="true">Skip</motion.span>
      <div className="row" style={{ alignItems: 'flex-start', gap: 16 }}>
        <div className="stack grow" style={{ gap: 8 }}>
          <p className="small muted dots">{[job.company, job.place, job.age].filter(Boolean).map((t) => <span key={t}>{t}</span>)}</p>
          <h2>{job.title}</h2>
        </div>
        <Ring fit={job.fit} size={84} hot />
      </div>
      {job.reason && <p style={{ fontSize: 16, color: 'var(--ink2)' }}>{job.reason}</p>}
      <div className="stack" style={{ gap: 8 }}>
        <div className="row between small"><span className="muted">Pay</span><strong>{job.pay ? `₹${job.pay} lakh` : 'Not stated'}</strong></div>
        <PayLine pay={job.pay} range={view.pay} top={top} />
      </div>
      <p className="small"><Safe care={job.care} />{job.care && <span className="muted"> · {job.note.text}</span>}</p>
      <Link to={jobPath(job.id)} className="small" draggable={false}>Read the whole post</Link>
      <div className="row between" style={{ marginTop: 'auto' }}>
        <Button big onClick={() => onWay('skip')} disabled={job.ready}>Skip</Button>
        <Button big look="accent" onClick={() => onWay('tailor')} disabled={job.ready}>{job.ready ? 'Résumé ready' : 'Tailor résumé'}</Button>
        <Button big look="strong" onClick={() => onWay('keep')}>Keep</Button>
      </div>
    </motion.article>
  )
}

export function TriageScreen() {
  const { data: view, error, load } = useData<JobsView>('jobs')
  const [order, setOrder] = useState<string[] | null>(null)
  const [done, setDone] = useState<{ id: string; way: Way }[]>([])
  const way = useRef<Way>('keep')
  useEffect(() => {
    if (view && !order) setOrder(view.jobs.map((j) => j.id))
  }, [view, order])

  const jobs = new Map(view?.jobs.map((j) => [j.id, j]))
  const now = order ? jobs.get(order[done.length]) : undefined
  const kept = (id: string, on: boolean) => void call(`jobs/${encodeURIComponent(id)}/keep`, { on }).catch(() => {})

  const choose = (w: Way) => {
    if (!now || (w !== 'keep' && now.ready)) return
    way.current = w
    if (w === 'skip') skip(now.id, true)
    else kept(now.id, true)
    if (w === 'tailor') void tailor(now)
    setDone([...done, { id: now.id, way: w }])
  }
  const undo = () => {
    const last = done[done.length - 1]
    if (!last) return
    if (last.way === 'skip' && !undoSkip(last.id)) {
      toast('That one was already taken off.')
      return
    }
    if (last.way !== 'skip') kept(last.id, false)
    if (last.way === 'tailor') toast('It is back. The résumé is still being made.')
    setDone(done.slice(0, -1))
  }

  // Before the card is painted, so the first key press is never lost.
  useLayoutEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector('[role=dialog]')) return
      const w = ({ ArrowRight: 'keep', ArrowUp: 'tailor', ArrowLeft: 'skip' } as const)[e.key as 'ArrowUp']
      if (w) {
        e.preventDefault()
        choose(w)
      } else if (e.key.toLowerCase() === 'z') undo()
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  if (error && !view) return <Trouble text={error.message} again={load} />
  if (!view || !order) return <Bones heights={[46, 480]} />
  const top = scaleTop(view.pay.target, view.jobs.map((j) => j.pay))
  const count = (w: Way) => done.filter((d) => d.way === w).length
  return (
    <>
      <div className="bar">
        <div className="row"><Link to="/" className="btn square" aria-label="Back to the shortlist"><Icon name="back" /></Link>
          <h1 style={{ fontSize: 30 }}>One by one</h1></div>
        {now && <span className="small muted">{done.length + 1} of {order.length}</span>}
      </div>
      <div className="triage">
        <section>
          <div className="deck">
            <AnimatePresence custom={way.current} mode="popLayout">
              {now ? <Card key={now.id} job={now} view={view} top={top} onWay={choose} /> : (
                <motion.div key="end" className="tcard" initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }}
                  style={{ justifyContent: 'center', alignItems: 'center', textAlign: 'center', cursor: 'default' }}>
                  <h2>{order.length ? 'That’s all of them' : 'No jobs to go through yet'}</h2>
                  <p className="muted">{order.length
                    ? `You kept ${plural(count('keep') + count('tailor'), 'job')}${count('tailor') ? `, and ${plural(count('tailor'), 'résumé')} will be ready soon` : ''}.`
                    : 'Run a search first.'}</p>
                  <Link className="btn strong" to="/">Back to your shortlist</Link>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
          <div className="row" style={{ justifyContent: 'center', gap: 16, marginTop: 12 }}>
            <span className="small muted keys">Drag, or use ← ↑ →</span><span className="small muted swipe">Swipe right to keep, left to skip</span>
            <Button look="bare" onClick={undo} disabled={!done.length}>Undo<span className="keys"> · Z</span></Button>
          </div>
        </section>
        <aside className="pileup" aria-label="So far">
          {([['keep', 'Kept', 'Right arrow', ''], ['tailor', 'Tailor résumé', 'Up arrow', 'hot'], ['skip', 'Skipped', 'Left arrow', '']] as const).map(([w, name, key, c]) => (
            <div key={w} className={c}>
              <div className="row between"><strong>{name}</strong>
                <motion.span key={count(w)} className="n" initial={{ scale: 1.3 }} animate={{ scale: 1 }} transition={settle}>{count(w)}</motion.span></div>
              <span className="small muted">{key}</span>
            </div>
          ))}
        </aside>
      </div>
    </>
  )
}
