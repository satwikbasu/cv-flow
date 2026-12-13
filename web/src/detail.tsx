// One job in full: fit, skills, safety, what to know and the whole post.
import { AnimatePresence, motion } from 'motion/react'
import { type CSSProperties, useLayoutEffect, useState } from 'react'
import { call, type FullJob, type JobsView, useData } from './api'
import { Safe, TailorButton } from './jobs'
import { go, jobPath, Link } from './nav'
import { ProSlot } from './pro'
import { skip, useHidden } from './skips'
import { Bones, Button, copyText, Icon, Out, PayLine, payScaleWords, Ring, riseAt, soft, Trouble } from './ui'
import { lakh, scaleTop, skillText, whatsapp } from './words'

const Unfold = ({ open, children }: { open: boolean; children: React.ReactNode }) => (
  <AnimatePresence initial={false}>
    {open && (
      <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }}
        exit={{ height: 0, opacity: 0 }} transition={soft} style={{ overflow: 'hidden' }}>{children}</motion.div>
    )}
  </AnimatePresence>
)

function Fit({ job }: { job: FullJob }) {
  const [open, setOpen] = useState(true)
  return (
    <motion.section className="tile" {...riseAt(1)}>
      <h2>Fit</h2>
      <div className="row wrap" style={{ gap: 22 }}>
        <Ring fit={job.fit} size={150} hot word="out of 100" />
        <Button look="bare" aria-expanded={open} onClick={() => setOpen(!open)} style={{ color: 'var(--accent-text)' }}>
          {open ? 'Hide why' : 'Why this score'}
        </Button>
      </div>
      <Unfold open={open}>
        <div className="stack" style={{ gap: 10, borderTop: '1px solid var(--line)', paddingTop: 14 }}>
          <p>{job.reason || 'The AI service gave no reason for this score.'}</p>
          {job.note.text && !job.ready && !job.tailoring && <p className={`small t-${job.note.tone}`}>{job.note.text}</p>}
        </div>
      </Unfold>
    </motion.section>
  )
}

function Skills({ job }: { job: FullJob }) {
  const { both, new: fresh, yours } = job.skills
  const asked = both.length + fresh.length
  return (
    <motion.section className="tile" {...riseAt(2)}>
      <div className="row between wrap"><h2>Skills</h2>
        {asked > 0 && <span className="small muted">You have {both.length} of {asked} they name</span>}
      </div>
      {asked === 0 ? <p className="muted">This post does not name any must-have skills.</p> : (
        <div className="venn">
          <div><span className="label tip t-good">You have</span>
            {yours.map((s) => <span key={s} className="skill">{skillText(s)}</span>)}</div>
          <div style={{ alignSelf: 'center' }}>{both.length > 0 && <span className="label tip">Both</span>}{both.map((s) => <span key={s} className="skill both">{skillText(s)}</span>)}</div>
          <div><span className="label tip" style={{ color: 'var(--pro)' }}>{fresh.length ? 'New for you' : 'They ask for'}</span>
            {fresh.map((s) => <span key={s} className="skill new">{skillText(s)}</span>)}</div>
        </div>
      )}
    </motion.section>
  )
}

function Safety({ job }: { job: FullJob }) {
  const [open, setOpen] = useState(false)
  const [live, setLive] = useState<'idle' | 'asking' | boolean | null>('idle')
  const bad = job.checks.filter((c) => !c.ok).length
  const ask = async () => {
    setLive('asking')
    const got = await call<{ open: boolean | null }>(`jobs/${encodeURIComponent(job.id)}/open`, {}).catch(() => ({ open: null }))
    setLive(got.open)
  }
  const said = live === 'idle' ? 'Is it still open?' : live === 'asking' ? 'Asking the company’s page…'
    : live === true ? 'Still open. Checked just now.' : live === false ? 'This post is gone. The company closed it.'
      : 'Could not tell. Open the post to check.'
  return (
    <motion.section className="tile" {...riseAt(3)}>
      <h2>Safety</h2>
      <button type="button" className={`shield ${bad ? 'care' : ''}`} aria-expanded={open} onClick={() => setOpen(!open)}>
        <svg width="44" height="50" viewBox="0 0 44 50" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M22 3l17 6v13c0 11-7.5 19-17 24C12.5 41 5 33 5 22V9z" fill="currentColor" fillOpacity=".12" />
          <motion.path d={bad ? 'M22 17v9M22 32h.01' : 'M15 25l5 5 9-10'} initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: 0.35, duration: 0.4 }} />
        </svg>
        <span className="stack">
          <strong style={{ fontSize: 16 }}>{bad ? (bad === 1 ? 'One thing to check' : `${bad} things to check`) : 'Checks clear'}</strong>
          <span className="small muted">{open ? 'Hide the checks' : 'See what we checked'}</span>
        </span>
      </button>
      <Unfold open={open}>
        <ul className="stack" style={{ gap: 10 }}>
          {job.checks.map((c, i) => (
            <motion.li key={c.text} className="row" {...riseAt(i)} style={{ alignItems: 'flex-start', fontSize: 14 }}>
              <span className={c.ok ? 't-good' : 't-care'} style={{ marginTop: 3 }}><Icon name={c.ok ? 'ok' : 'care'} /></span>{c.text}
            </motion.li>
          ))}
        </ul>
      </Unfold>
      {job.can_check && (
        <div className="row" style={{ marginTop: 'auto', paddingTop: 12, borderTop: '1px solid var(--line)' }}>
          <span className={`grow ${live === false ? 't-bad' : ''}`} style={{ fontSize: 14 }} aria-live="polite">{said}</span>
          <Button onClick={ask} busy={live === 'asking'}>{live === 'idle' || live === 'asking' ? 'Check now' : 'Check again'}</Button>
        </div>
      )}
    </motion.section>
  )
}

function Know({ job, view }: { job: FullJob; view: JobsView | null }) {
  const range = view?.pay ?? { min: 0, target: 0 }
  const top = scaleTop(range.target, [job.pay])
  return (
    <motion.section className="tile" {...riseAt(4)}>
      <h2>What to know</h2>
      <ul className="bullets">{job.know.map((k) => <li key={k}><span>{k}</span></li>)}</ul>
      <div className="stack" style={{ gap: 12, marginTop: 'auto' }}>
        <div className="row between small muted"><span>Where the pay sits</span><span>{payScaleWords(range)}</span></div>
        <PayLine pay={job.pay} range={range} top={top} />
        <div className="row between small muted" aria-hidden="true">
          {[0, 1, 2, 3, 4].map((i) => <span key={i}>₹{(top / 4) * i}{i === 4 ? ' lakh' : ''}</span>)}
        </div>
      </div>
    </motion.section>
  )
}

const isHeading = (line: string) => line.length <= 48 && !/[.,;:]$/.test(line)

export function DetailScreen({ id }: { id: string }) {
  const { data: job, error, load } = useData<FullJob>(`jobs/${encodeURIComponent(id)}`)
  const { data: view } = useData<JobsView>('jobs')
  const hidden = useHidden()
  const list = (view?.jobs ?? []).filter((j) => !hidden.has(j.id))
  const at = list.findIndex((j) => j.id === id)
  const near = (step: number) => list[(at + step + list.length) % list.length]
  const many = at >= 0 && list.length > 1

  useLayoutEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (!many || e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test((e.target as HTMLElement).tagName)) return
      if (e.key === 'ArrowRight') go(jobPath(near(1).id))
      if (e.key === 'ArrowLeft') go(jobPath(near(-1).id))
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="row between">
        <Link to="/" className="btn bare" style={{ paddingLeft: 8, color: 'var(--ink)' }}><Icon name="back" />Shortlist</Link>
        {many && (
          <div className="row" style={{ gap: 8 }}>
            <span className="small muted">{at + 1} of {list.length}</span>
            <Link className="btn square" aria-label="Previous job" to={jobPath(near(-1).id)}><Icon name="back" /></Link>
            <Link className="btn square" aria-label="Next job" to={jobPath(near(1).id)}><Icon name="next" /></Link>
          </div>
        )}
      </div>
      {error ? <Trouble text={error.message} again={error.status === 404 ? undefined : load} />
        : !job ? <Bones heights={[190, 360, 240]} /> : (
          <motion.div key={id} className="stack" style={{ gap: 20 } as CSSProperties}>
            <motion.section className="tile hero" initial={{ scale: 0.97, y: 14, opacity: 0.4 }} animate={{ scale: 1, y: 0, opacity: 1 }}
              transition={soft} style={{ padding: 'clamp(20px, 3vw, 34px)' }}>
              <div className="row between wrap" style={{ alignItems: 'flex-start', gap: 20 }}>
                <div className="stack grow" style={{ gap: 10, flexBasis: 300 }}>
                  <p className="muted dots" style={{ fontSize: 14 }}>
                    <strong style={{ color: 'var(--ink)', fontWeight: 600 }}>{job.company}</strong>
                    {[job.place, job.age, job.source].filter(Boolean).map((x) => <span key={x}>{x}</span>)}
                    <Safe care={job.care} />
                  </p>
                  <h1>{job.title}</h1>
                </div>
                <div className="stack">
                  <span className="display" style={{ fontSize: 28, lineHeight: 1.1 }}>{job.pay ? lakh(job.pay) : 'Pay not stated'}</span>
                  <span className="small muted">{job.pay ? 'a year' : 'Ask before you apply'}</span>
                </div>
              </div>
              {job.note.tone === 'bad' && <div className="note bad" role="alert">{job.note.text}</div>}
              {job.tailoring && <p className="small t-busy" role="status">{job.note.text}</p>}
              <div className="row wrap actions">
                <TailorButton job={job} />
                <Out href={job.url}>Open post<Icon name="out" /></Out>
                <ProSlot name="job" job={job} />
                {job.can_skip && <Button onClick={() => {
                  skip(job.id)
                  go(many ? jobPath(near(1).id) : '/', true)
                }}>Not for me</Button>}
                <span className="grow" style={{ flexBasis: 0 }} />
                <Out href={whatsapp(job.title, job.company, job.url)}><Icon name="share" />WhatsApp</Out>
                <Button onClick={() => copyText(job.url, 'Link copied')}>Copy link</Button>
              </div>
            </motion.section>
            <div className="tiles"><Fit job={job} /><Skills job={job} /></div>
            <div className="tiles"><Safety key={id} job={job} /><Know job={job} view={view} /></div>
            <motion.section className="tile" {...riseAt(5)}>
              <div className="row between wrap"><h2>The full post</h2><span className="small muted">As the company wrote it</span></div>
              {job.post.length ? (
                <div className="post">{job.post.map((p, i) => isHeading(p) ? <strong key={i}>{p}</strong> : <p key={i}>{p}</p>)}</div>
              ) : <p className="muted">The text of this post was not saved. Open the post to read it.</p>}
            </motion.section>
          </motion.div>
        )}
    </div>
  )
}
