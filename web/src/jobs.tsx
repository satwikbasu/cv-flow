// Home: the sieve, the shortlist and what was taken out.
import { AnimatePresence, motion } from 'motion/react'
import { type ReactNode, useEffect, useState } from 'react'
import { type Boot, call, type Job, type JobsView, message, type Search, type Tray, useData, useLive } from './api'
import { jobPath, Link } from './nav'
import { ProSlot } from './pro'
import { Sieve, SievePanel, TRAYS } from './sieve'
import { skip, useHidden } from './skips'
import { Allowance, Bones, Button, Icon, PayLine, Ring, rise, riseAt, soft, toast, Trouble } from './ui'
import { clock, nextDaily, payText, plural, scaleTop } from './words'

export async function tailor(job: Pick<Job, 'id'>) {
  try {
    await call(`jobs/${encodeURIComponent(job.id)}/tailor`, {})
  } catch (e) {
    toast(message(e))
  }
}

export async function findJobs() {
  try {
    await call('search', {})
    return true
  } catch (e) {
    toast(message(e))
    return false
  }
}

/** The running search, with a clock that moves every second. */
export function useSearch(start: Search | undefined) {
  const [search, setSearch] = useState<Search>({ running: false })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (start) setSearch(start)
  }, [start])
  useLive((s) => {
    if (s) {
      setSearch(s)
      setTick(0)
    }
  })
  useEffect(() => {
    if (!search.running) return
    const t = setInterval(() => setTick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [search.running, search.seconds])
  return { ...search, seconds: (search.seconds ?? 0) + tick }
}

const stageTitle = { gather: 'Looking for new posts', read: 'Reading each post', rank: 'Picking your best matches' }

export function searchProgress(s: Search) {
  if (s.stage === 'rank') return 0.94
  if (s.stage === 'read') return 0.12 + 0.78 * ((s.read ?? 0) / Math.max(1, s.total ?? 1))
  return 0.05
}

export function searchLine(s: Search) {
  const time = clock(s.seconds ?? 0)
  if (s.waiting) return `Waiting for your AI service’s free limit to refill · ${time}`
  if (s.stage === 'read') return `${s.read} of ${s.total} read · ${time}`
  if (s.stage === 'rank') return `Comparing ${plural(s.passed ?? 0, 'job')} with your résumé · ${time}`
  return `Company sites first · ${time}`
}

const verdictWord: Record<Tray | 'pass', string> = {
  pass: 'Passed', scam: 'Scam', pay: 'Low pay', skills: 'Skills', level: 'Level', other: 'No match',
}

export function LiveFeed({ search, most = 6 }: { search: Search; most?: number }) {
  const items = [...(search.feed ?? [])].reverse().slice(0, most)
  if (!items.length) return <p className="muted small">The first posts show up here in a moment.</p>
  return (
    <ul className="wirefeed">
      <AnimatePresence initial={false}>
        {items.map((f) => (
          <motion.li key={f.n} layout initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }} transition={soft}>
            <span className="stack grow">
              <span className="cut" style={{ fontSize: 14, fontWeight: 500 }}>{f.title}</span>
              <span className="small muted cut">{f.why || f.company}</span>
            </span>
            <span className={`small ${f.verdict === 'pass' ? 't-good' : f.verdict === 'scam' ? 't-bad' : 't-plain'}`}
              style={{ fontWeight: 600 }}>{verdictWord[f.verdict]}</span>
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
  )
}

/** What the panel says when no search is running. */
function story(view: JobsView, shown: number) {
  const { last, left, ai } = view
  const limit = last?.notices.some((n) => n.includes('daily limit'))
  const key = last?.notices.some((n) => n.includes('did not accept the key'))
  const spent = left.searches === 0
  if (!last?.at) {
    if (last?.error) return { title: 'The search stopped', sub: last.error, kind: 'error' }
    return { title: 'Ready when you are', sub: 'A search takes 2 to 5 minutes. You can leave it and come back.', kind: 'first' }
  }
  if (key) return { title: `${ai} did not accept your key`, sub: 'No posts could be read. Check the key in Settings.', kind: 'key' }
  if (limit && !shown)
    return { title: `Your ${ai} limit is used up`, sub: 'The service stopped before the end. Try again later, or switch to another one.', kind: 'limit' }
  if (last.error) return { title: shown ? plural(shown, 'job') + ' from last time' : 'The search stopped', sub: last.error, kind: 'error' }
  if (!shown)
    return { title: 'Nothing worth your time today', sub: whyNothing(view), kind: 'none' }
  return {
    title: `${plural(shown, 'job')} worth your time`,
    sub: [
      last.checked === null ? '' : `${plural(last.checked, 'post')} checked.`,
      last.unread ? `${last.unread} left for next time.` : '',
      spent ? 'Your next search is ready tomorrow.' : 'Tap a tray to see what was taken out.',
    ].filter(Boolean).join(' '),
    kind: 'results',
  }
}

function whyNothing({ taken_out, pay }: JobsView) {
  const most = [...TRAYS].sort((a, b) => taken_out[b.id].length - taken_out[a.id].length)[0]
  if (!taken_out[most.id].length) return 'No new posts for these jobs and places. Try wider words, or look again tomorrow.'
  const why = {
    scam: 'Most posts looked like scams.',
    pay: `Most posts paid under your ₹${pay.min} lakh minimum.`,
    skills: 'Most posts asked for skills that are not on your résumé.',
    level: 'Most posts were for people with more experience.',
    other: 'Most posts were a weak match, or outside your places.',
  }[most.id]
  return `${why} You could widen what you look for.`
}

/** Open boards ask to be named; a company's own site is the normal case. */
function Meta({ job, short, children }: { job: Job; short?: boolean; children?: ReactNode }) {
  const source = short && !job.source.startsWith('via') ? '' : job.source
  return (
    <p className="small muted dots">
      {[job.company, job.place, job.age, source].filter(Boolean).map((x) => <span key={x}>{x}</span>)}
      {children}
    </p>
  )
}

export function Safe({ care }: { care: boolean }) {
  return (
    <span className={care ? 't-care' : 't-good'} style={{ fontWeight: 500 }}>
      {care ? 'One thing to check' : 'Checks clear'}
    </span>
  )
}

function Best({ job, view, top }: { job: Job; view: JobsView; top: number }) {
  return (
    <motion.article layout exit={{ opacity: 0, x: -60, rotate: -3 }} {...rise} className="card best">
      <div className="stack" style={{ gap: 10 }}>
        <span className="label t-accent">Your best fit</span>
        <Meta job={job}><Safe care={job.care} /></Meta>
        <h3><Link to={jobPath(job.id)}>{job.title}</Link></h3>
        {job.reason && <p style={{ color: 'var(--ink2)', maxWidth: 560 }}>{job.reason}</p>}
        {job.note.text && !job.ready && <p className={`small t-${job.note.tone}`} style={{ fontWeight: 500 }}>{job.note.text}</p>}
        <div className="row" style={{ maxWidth: 360, gap: 14 }}>
          <div className="grow"><PayLine pay={job.pay} range={view.pay} top={top} /></div>
          <strong style={{ fontSize: 14 }}>{job.pay ? payText(job.pay) : 'Pay not stated'}</strong>
        </div>
        <div className="row wrap actions" style={{ marginTop: 4, gap: 8 }}>
          <TailorButton job={job} />
          <Link className="btn" to={jobPath(job.id)}>See details</Link>
          {!job.ready && <Button look="bare" onClick={() => skip(job.id)}>Not for me</Button>}
        </div>
      </div>
      <Ring fit={job.fit} size={112} hot word="fit" />
    </motion.article>
  )
}

export function TailorButton({ job, big }: { job: Job; big?: boolean }) {
  if (job.ready && !job.tailoring)
    return <Link className={`btn done ${big ? 'big' : ''}`} to={`/resumes/${encodeURIComponent(job.id)}`}><Icon name="ok" />Résumé ready</Link>
  return (
    <Button look="accent" big={big} busy={job.tailoring} onClick={() => tailor(job)}>
      {job.tailoring ? 'Tailoring' : 'Tailor résumé'}
    </Button>
  )
}

function Mini({ job, view, top, i }: { job: Job; view: JobsView; top: number; i: number }) {
  return (
    <motion.article layout exit={{ opacity: 0, scale: 0.94 }} {...riseAt(i)} className="quiet mini">
      <Ring fit={job.fit} size={52} />
      <div className="stack grow" style={{ gap: 3 }}>
        <Link className="name" to={jobPath(job.id)}>{job.title}</Link>
        <Meta job={job} short />
        {job.note.text && <span className={`small t-${job.note.tone}`} style={{ fontWeight: 500 }}>{job.note.text}</span>}
      </div>
      <div className="pay">
        <span>{payText(job.pay)}</span>
        <PayLine pay={job.pay} range={view.pay} top={top} />
      </div>
    </motion.article>
  )
}

function TakenOut({ view, open, onOpen }: { view: JobsView; open: Tray | null; onOpen: (t: Tray | null) => void }) {
  const full = TRAYS.filter((t) => view.taken_out[t.id].length)
  if (!full.length) return null
  return (
    <section className="stack" style={{ gap: 8 }} aria-label="Taken out" id="taken-out">
      <div className="bar"><h2>Taken out</h2></div>
      {full.map((t) => (
        <div key={t.id} className="out" data-open={open === t.id}>
          <button type="button" aria-expanded={open === t.id} onClick={() => onOpen(open === t.id ? null : t.id)}>
            <span className={`dot s-${t.id}`} aria-hidden="true" />
            <span className="grow">{t.label}</span>
            <strong className={`display ${t.id === 'scam' ? 't-bad' : ''}`} style={{ fontSize: 16 }}>{view.taken_out[t.id].length}</strong>
          </button>
          <AnimatePresence initial={false}>
            {open === t.id && (
              <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }} transition={soft} style={{ overflow: 'hidden' }}>
                <ul tabIndex={0} aria-label={t.label}>
                  {view.taken_out[t.id].map((p, i) => (
                    <li key={i} className="stack">
                      <span style={{ fontSize: 14, fontWeight: 500 }}>{p.title}{p.company && <span className="muted"> · {p.company}</span>}</span>
                      <span className="small muted">{p.why}</span>
                    </li>
                  ))}
                </ul>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      ))}
    </section>
  )
}

export function JobsScreen({ boot }: { boot: Boot }) {
  const { data: view, error, load } = useData<JobsView>('jobs')
  const search = useSearch(view?.search)
  const hidden = useHidden()
  const [open, setOpen] = useState<Tray | null>(null)
  useEffect(() => {
    if (view && open === null && view.taken_out.scam.length) setOpen('scam')
  }, [view === null]) // eslint-disable-line
  if (error && !view) return <Trouble text={error.message} again={load} />
  if (!view) return <Bones heights={[300, 46, 210, 110]} />

  const jobs = view.jobs.filter((j) => !hidden.has(j.id))
  const top = scaleTop(view.pay.target, jobs.map((j) => j.pay))
  const now = story(view, jobs.length)
  const spent = view.left.searches === 0
  const counts = search.running
    ? search.trays ?? {}
    : Object.fromEntries(TRAYS.map((t) => [t.id, view.taken_out[t.id].length]))
  const tray = (t: Tray) => {
    setOpen(t)
    document.getElementById('taken-out')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }
  const find = <Button look="strong" icon="find" onClick={findJobs} disabled={spent}>Find jobs</Button>
  const settings = (text: string, strong = true) => <Link className={`btn ${strong ? 'strong' : ''}`} to="/settings">{text}</Link>
  const actions = search.running ? (
    <Button look="strong" busy>Searching</Button>
  ) : now.kind === 'none' ? (
    <>{!spent && find}{settings('Edit what to look for')}</>
  ) : now.kind === 'key' ? settings('Check the key') : now.kind === 'limit' ? (
    <>{find}{settings('Switch service')}</>
  ) : spent && !boot.pro.on ? (
    <Link className="btn" to="/pro">What Pro will add</Link>
  ) : find

  const others = view.sites.length === 1 && view.sites[0] === 'feeds'
  const groups = view.groups.length
    ? view.groups.map((g) => ({ title: g.title, jobs: jobs.filter((j) => g.ids.includes(j.id)) })).filter((g) => g.jobs.length)
    : [{ title: 'Your shortlist', jobs }]

  return (
    <>
      <SievePanel
        title={search.running ? stageTitle[search.stage ?? 'gather'] : now.title}
        sub={search.running ? <span className="row" style={{ gap: 8 }}><span className="pulse" />{searchLine(search)}</span> : now.sub}
        actions={
          <div className="stack" style={{ alignItems: 'flex-end', gap: 8 }}>
            <div className="row wrap actions">{actions}</div>
            {!search.running && boot.daily.on && (
              <Link to="/settings" className="small muted">Next search on its own: {nextDaily(boot.daily.time)}</Link>
            )}
          </div>
        }
        progress={search.running ? searchProgress(search) : undefined}>
        <Sieve counts={counts} live={search.running ? search : undefined} open={open} onOpen={search.running ? undefined : tray}
          checked={search.running ? search.checked ?? null : view.last?.checked ?? 0}
          kept={search.running ? search.passed ?? 0 : view.last?.at ? jobs.length : null}
          faded={!search.running && now.kind === 'first'}
          paused={now.kind === 'limit' && !search.running}
          label={search.running ? 'Passed so far' : 'For you'} />
      </SievePanel>

      {!search.running && view.last && now.kind === 'results' && view.last.notices.map((n) => (
        <div key={n} className="note care" style={{ marginTop: 12 }}>{n}</div>
      ))}

      <div className="home">
        <main>
          {jobs.length > 0 && groups.map((g, gi) => (
            <section key={g.title} className="stack" style={{ gap: 12 }}>
              <div className="bar">
                <h2>{search.running ? 'From your last search' : g.title}</h2>
                {gi === 0 && jobs.length > 1 && (
                  <nav className="seg" aria-label="View">
                    <Link to="/triage">One by one</Link>
                    <span aria-current="page">List</span>
                  </nav>
                )}
              </div>
              <AnimatePresence mode="popLayout">
                {gi === 0 && <Best key={g.jobs[0].id} job={g.jobs[0]} view={view} top={top} />}
              </AnimatePresence>
              <div className="minis">
                <AnimatePresence mode="popLayout">
                  {g.jobs.slice(gi === 0 ? 1 : 0).map((j, i) => <Mini key={j.id} job={j} view={view} top={top} i={i} />)}
                </AnimatePresence>
              </div>
            </section>
          ))}
          {search.running && !jobs.length && (
            <section className="stack" style={{ gap: 12 }}>
              <div className="bar"><h2 className="row"><span className="pulse" />Just read</h2></div>
              <LiveFeed search={search} most={8} />
            </section>
          )}
          {!search.running && view.last?.at && jobs.length < 3 && others && (
            <div className="quiet row wrap" style={{ padding: '14px 18px' }}>
              <span className="grow" style={{ flexBasis: 260 }}>Looking for more? Naukri, Indeed and LinkedIn cover many more fields.</span>
              <Link className="btn" to="/settings">Choose where to look</Link>
            </div>
          )}
          {!jobs.length && !search.running && now.kind === 'first' && <HowItGoes />}
        </main>
        <aside>
          {search.running ? jobs.length > 0 && (
            <section className="stack" style={{ gap: 8 }}>
              <div className="bar"><h2 className="row"><span className="pulse" />Just read</h2></div>
              <LiveFeed search={search} />
            </section>
          ) : <TakenOut view={view} open={open} onOpen={setOpen} />}
          <section className="quiet stack" style={{ gap: 12, padding: '16px 18px' }}>
            <span className="label">{view.left.searches === null ? 'Your plan' : 'Left today'}</span>
            <Allowance left={view.left} />
          </section>
          <ProSlot name="home" />
        </aside>
      </div>
    </>
  )
}

function HowItGoes() {
  const beats = [
    ['Find jobs', 'We look at company hiring pages and open job boards.'],
    ['Sieve', 'Scams, low pay and poor fits fall into the trays. You can check each one.'],
    ['Apply yourself', 'Pick a job, get a résumé tailored to it, and send it.'],
  ]
  return (
    <div className="minis" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))' }}>
      {beats.map(([title, text], i) => (
        <motion.div key={title} className="quiet stack" {...riseAt(i)} style={{ padding: 20, gap: 6, transition: undefined }}>
          <h3>{title}</h3>
          <p className="muted">{text}</p>
        </motion.div>
      ))}
    </div>
  )
}
