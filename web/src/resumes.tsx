// The master résumé and each tailored one, drawn as a page, with a slider from old to new wording.
import { animate, motion, type MotionValue, useMotionValue, useReducedMotionConfig, useTransform } from 'motion/react'
import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { type Page, type ResumesView, type Row, useData } from './api'
import { go, jobPath, Link } from './nav'
import { ProSlot } from './pro'
import { Allowance, Bones, Button, Confirm, Icon, Trouble } from './ui'
import { plural } from './words'

function Morph({ row, at, i }: { row: Row & { kind: 'bullet' }; at: MotionValue<number>; i: number }) {
  // Lines change one after the other as the slider moves.
  const p = useTransform(at, [Math.min(i * 9, 50), Math.min(i * 9, 50) + 45], [0, 1])
  const old = useTransform(p, [0, 0.55], [1, 0])
  const now = useTransform(p, [0.45, 1], [0, 1])
  const mark = useTransform(p, [0.7, 1], ['rgba(210,85,45,0)', 'rgba(210,85,45,0.12)'])
  return (
    <motion.li className="line" style={{ backgroundColor: mark }}>
      <motion.span style={{ opacity: old }}>{row.was}</motion.span>
      <motion.span style={{ opacity: now }}>{row.text}</motion.span>
    </motion.li>
  )
}

export function Sheet({ page, at }: { page: Page; at: MotionValue<number> }) {
  let changed = 0
  const [name, ...contact] = page.head
  return (
    <article className="sheet" aria-label="Résumé page">
      <h1>{name}</h1>
      {contact.map((c) => <p key={c} style={{ color: '#4f5d6b', fontSize: '0.95em' }}>{c.replaceAll(' | ', ' · ')}</p>)}
      {page.sections.map((s, si) => (
        <section key={si}>
          {s.title && <h2>{s.title}</h2>}
          <ul>
            {s.rows.map((r, i) => r.kind === 'entry' ? (
              <li key={i}>
                <div className="entry"><strong>{r.title}</strong><span>{r.right}</span></div>
                {(r.sub || r.subright) && <div className="entry" style={{ marginTop: 0 }}><em>{r.sub}</em><span>{r.subright}</span></div>}
              </li>
            ) : r.kind === 'bullet' ? (r.was ? <Morph key={i} row={r} at={at} i={changed++} /> : <li key={i} className="line"><span>{r.text}</span></li>)
              : <li key={i}>{r.text}</li>)}
          </ul>
        </section>
      ))}
    </article>
  )
}

const Thumb = ({ hot }: { hot?: boolean }) => (
  <svg width="50" height="68" viewBox="0 0 50 68" aria-hidden="true"><rect width="50" height="68" rx="4" fill="var(--sheet)" />
    <path d="M7 10h22" stroke="#17212B" strokeWidth="4" /><path d="M7 18h30M7 26h34M7 40h30" stroke="#C9D2DA" strokeWidth="2.4" /><path d="M7 33h34M7 47h26" stroke={hot ? '#F2A386' : '#C9D2DA'} strokeWidth="2.4" /></svg>
)

const when = (iso: string) => (iso ? new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) : '')

export function ResumesScreen({ id }: { id: string | null }) {
  const { data: list, error, load } = useData<ResumesView>('resumes')
  const key = id ?? 'master'
  const { data: page, error: pageError } = useData<Page>(`resumes/${encodeURIComponent(key)}/page`)
  const calm = useReducedMotionConfig()
  const at = useMotionValue(100)
  const [shown, setShown] = useState(100)
  const run = useRef<ReturnType<typeof animate> | null>(null)
  const [replacing, setReplacing] = useState(false)
  const changed = page?.sections.flatMap((s) => s.rows).filter((r) => r.kind === 'bullet' && r.was).length ?? 0

  const slide = (to: number, from?: number) => {
    run.current?.stop()
    if (from !== undefined) at.set(from)
    if (calm) {
      at.set(to)
      setShown(to)
    } else run.current = animate(at, to, { duration: 1.6, ease: 'easeInOut', onUpdate: (v) => setShown(Math.round(v)) })
  }
  // A tailored résumé opens by playing the change once.
  useEffect(() => {
    if (changed) slide(100, 0)
    else at.set(100)
    return () => run.current?.stop()
  }, [key, changed]) // eslint-disable-line

  if (error && !list) return <Trouble text={error.message} again={load} />
  if (!list) return <Bones heights={[40, 600]} />
  const doc = list.tailored.find((t) => t.id === id)
  const open = (to: string | null) => go(to ? `/resumes/${encodeURIComponent(to)}` : '/resumes')
  return (
    <div className="resumes">
      <div className="stack" style={{ gap: 18, minWidth: 0 }}>
        <h1 style={{ fontSize: 30 }}>Résumés</h1>
        <div className="docs">
          <button type="button" className="doc" aria-pressed={!id} onClick={() => open(null)}><Thumb />
            <span className="stack grow"><strong style={{ fontSize: 14 }}>Master résumé</strong><span className="small muted">Every version starts here</span></span></button>
          {list.tailored.map((t) => (
            <button key={t.id} type="button" className="doc" aria-pressed={id === t.id} onClick={() => open(t.id)}><Thumb hot />
              <span className="stack grow"><strong className="cut" style={{ fontSize: 14 }}>{t.company}</strong><span className="small muted">{t.title}</span><span className="small muted">{when(t.at)}</span></span></button>
          ))}
        </div>
        {!list.tailored.length && <p className="small muted">Tailor one for a job and it shows up here.</p>}
        <Link to="/" className="btn bare" style={{ justifyContent: 'flex-start', color: 'var(--accent-text)' }}><Icon name="plus" />Tailor for a job</Link>
        <div className="quiet" style={{ padding: 14 }}><Allowance left={list.left} kind="resumes" /></div>
      </div>

      <div style={{ minWidth: 0 }}>{page ? <motion.div key={key} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}><Sheet page={page} at={at} /></motion.div>
        : pageError ? <div className="note">{pageError.message}</div> : <Bones heights={[700]} />}</div>

      <div className="side">
        <div><span className="small muted">{doc ? `Tailored for ${doc.company}` : 'Your starting point'}</span><h2 style={{ fontSize: 24 }}>{doc ? doc.title : 'Master résumé'}</h2></div>
        {changed > 0 && (
          <div className="card stack" style={{ gap: 8, padding: 18 }}>
            <div className="row between small"><strong className={shown < 50 ? '' : 'muted'}>Before</strong><strong className={shown < 50 ? 'muted' : 't-accent'}>After</strong></div>
            <input type="range" min="0" max="100" value={shown} style={{ '--at': `${shown}%` } as CSSProperties} aria-label="From the old wording to the new"
              aria-valuetext={shown < 50 ? 'Before' : 'After'} onChange={(e) => {
                run.current?.stop()
                at.set(Number(e.target.value))
                setShown(Number(e.target.value))
              }} />
            <div className="row" style={{ gap: 6 }}>{([['Before', () => slide(0)], ['Play', () => slide(100, 0)], ['After', () => slide(100)]] as const).map(([t, f]) => <Button key={t} className="grow" style={{ padding: 0 }} onClick={f}>{t}</Button>)}</div>
          </div>
        )}
        {doc && page && (
          <div className="stack" style={{ gap: 8 }}><strong className="small muted">What changed</strong>
            <ul className="bullets" style={{ fontSize: 14 }}>
              <li><span>{changed ? `${plural(changed, 'line')} reworded, marked on the page.` : 'No line was reworded. Your own words fit this job.'}</span></li>
              <li><span>Sections and projects are in the order that suits this job.</span></li></ul>
            <p className="small muted">New numbers, tools and seniority are blocked. Still, read it before you send it.</p></div>
        )}
        {!doc && <p className="muted">Built from the file you gave us. Every tailored résumé starts from this one, so keep it right.</p>}
        <div className="stack" style={{ gap: 8 }}>
          {(doc ? doc.pdf : list.master.pdf) ? <a className="btn strong big" href={`/api/resumes/${encodeURIComponent(key)}/pdf`} download><Icon name="save" />Save PDF</a>
            : <p className="note care">The PDF is no longer on this computer.</p>}
          <div className="row wrap actions">
            {doc ? <Link className="btn grow" to={jobPath(doc.id)}>Open the job</Link> : <Button className="grow" onClick={() => setReplacing(true)}>Replace with a new file</Button>}
            <ProSlot name="resume" id={key} title={doc?.title} />
          </div>
        </div>
      </div>
      {replacing && <Confirm title="Replace your résumé?" yes="Choose a new file" onClose={() => setReplacing(false)} onYes={() => go('/setup?replace=1')}>
        <p>We read the new file and write your profile and master résumé again. Résumés you already tailored are kept.</p></Confirm>}
    </div>
  )
}
