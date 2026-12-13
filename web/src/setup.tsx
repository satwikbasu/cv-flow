// First run. One input, then one panel that grows: read you, five taps, AI key, profile, search.
import { AnimatePresence, motion } from 'motion/react'
import { type DragEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { type Boot, call, type JobsView, type Look, type SetupView, useAction, useData } from './api'
import { findJobs, LiveFeed, searchLine, searchProgress, useSearch } from './jobs'
import { PayRange, Places, Words, Years } from './look'
import { go } from './nav'
import { ServiceForm } from './service'
import { Sieve } from './sieve'
import { Bones, Button, Icon, type IconName, Logo, riseAt, soft, Spinner, toast, Trouble, useReload } from './shared'
import { lakh, listText, skillText, yearsText } from './words'

const MOST = 5 * 1024 * 1024
const questions = ['job', 'place', 'experience', 'pay', 'when'] as const
type Question = (typeof questions)[number]

interface Answers extends Omit<Look, 'years'> {
  years: number | null
  daily: boolean
  asked: number // how many of the five are answered
}
const blank: Answers = { terms: [], places: [], years: null, min_pay: 0, target_pay: 0, daily: false, asked: 0 }
const KEEP = 'cvflow-setup' // a reload in the middle keeps the answers

function Step({ icon, state, title, sub, children }: {
  icon: IconName
  state: 'now' | 'ok' | 'busy' | 'wait'
  title: string
  sub?: ReactNode
  children?: ReactNode
}) {
  const at = useRef<HTMLElement>(null)
  useEffect(() => {
    // The new step slides into view, so the page always follows the story.
    if (state !== 'ok') setTimeout(() => at.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 120)
  }, [state])
  return (
    <motion.section ref={at} layout="position" className="step" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={soft} style={{ scrollMarginBottom: 60 }}>
      <motion.span className={`mark ${state}`} initial={{ scale: 0.6 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 500, damping: 18 }}><Icon name={icon} size={22} /></motion.span>
      <div>
        <div className="head">
          <div><h2>{title}</h2>{sub && <p className="muted">{sub}</p>}</div>
          {state === 'ok' ? <motion.span className="t-good" initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 500, damping: 16 }} aria-label="Done"><Icon name="ok" size={24} /></motion.span>
            : state === 'busy' ? <span className="t-accent"><Spinner size={22} /></span> : null}
        </div>
        {children && <div className="body">{children}</div>}
      </div>
    </motion.section>
  )
}

const readingWords = ['Opening your file', 'Finding your work', 'Looking for skills']

function Reading() {
  const [i, setI] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setI((n) => Math.min(n + 1, readingWords.length - 1)), 550)
    return () => clearInterval(t)
  }, [])
  return <AnimatePresence mode="wait"><motion.span key={i} className="chip" style={{ background: 'var(--press)', alignSelf: 'flex-start' }} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.15 }}>{readingWords[i]}…</motion.span></AnimatePresence>
}

function Found({ found }: { found: NonNullable<SetupView['found']> }) {
  const chips = [found.years === null ? '' : yearsText(found.years), ...found.places, ...found.roles.slice(0, 1), ...found.skills.map(skillText)].filter(Boolean)
  const tints = ['s-pay', 's-level', 's-skills', 's-other']
  if (!chips.length) return <p className="muted">The file is read. Tell us the rest with a few taps.</p>
  return (
    <div className="options">
      {chips.map((c, i) => (
        <motion.span key={c} className={`chip ${tints[i % 4]}`} style={{ minHeight: 34, color: 'var(--ink)' }} initial={{ opacity: 0, scale: 0.7 }}
          animate={{ opacity: 1, scale: 1 }} transition={{ type: 'spring', stiffness: 420, damping: 20, delay: i * 0.05 }}>{c}</motion.span>
      ))}
    </div>
  )
}

function summary(q: Question, a: Answers) {
  if (q === 'job') return a.terms.length > 1 ? `${a.terms[0]} +${a.terms.length - 1}` : a.terms[0]
  if (q === 'place') return a.places.length > 2 ? `${a.places.length} places` : listText(a.places)
  if (q === 'experience') return yearsText(a.years ?? 0)
  if (q === 'pay') return a.min_pay ? `From ${lakh(a.min_pay)}` : 'Any pay'
  return a.daily ? 'Every morning' : 'When I ask'
}

function Five({ answers, set, found }: { answers: Answers; set: (a: Answers) => void; found: SetupView['found'] }) {
  const [at, setAt] = useState(Math.min(answers.asked, 4))
  const [wrong, setWrong] = useState('')
  const q = questions[at]
  const box = useRef<HTMLDivElement>(null)
  const moved = useRef(false)
  useEffect(() => {
    // A taller question must not hide its own button below the screen.
    if (moved.current) setTimeout(() => box.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 60)
    moved.current = true
  }, [at])
  const first = found?.name.split(' ')[0]
  const ask = {
    job: 'What job do you want next?', place: `Where do you want to work${first ? `, ${first}` : ''}?`, experience: 'How much experience do you have?',
    pay: 'What pay are you looking for?', when: 'When should we look?',
  }[q]
  const next = (now = answers) => {
    const problem = q === 'job' && !now.terms.length ? 'Add at least one job title.' : q === 'place' && !now.places.length ? 'Pick at least one place, or Remote.'
      : q === 'experience' && now.years === null ? 'Slide to your years. Leave it at the start if you are a fresher, and tap Fresher.' : ''
    setWrong(problem)
    if (problem) return
    const asked = Math.max(now.asked, at + 1)
    set({ ...now, asked })
    if (at < 4) setAt(asked > at + 1 && asked < 5 ? asked : at + 1)
  }
  return (
    <>
      <div className="options" role="group" aria-label="Your answers">
        {questions.map((x, i) => {
          const open = i <= answers.asked
          return (
            <button key={x} type="button" className="chip" aria-pressed={i === at} disabled={!open} onClick={() => setAt(i)}
              style={{ minHeight: 36, opacity: open ? 1 : 0.5, background: i !== at && i < answers.asked ? 'var(--safe-wash)' : undefined }}>
              {i < answers.asked && i !== at && <Icon name="ok" size={12} />}{i < answers.asked ? summary(x, answers) : x}
            </button>
          )
        })}
      </div>
      <motion.div key={q} ref={box} className="ask" style={{ scrollMarginBottom: 90, scrollMarginTop: 80 }} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} transition={soft}>
        <div className="row between" style={{ alignItems: 'flex-start' }}><h3>{ask}</h3><span className="small muted">{at + 1}/5</span></div>
        {q === 'job' && <Words label="Job titles" hideLabel hint="For example, data analyst" list={answers.terms}
          ideas={found?.ideas.length ? found.ideas : ['Software engineer', 'Data analyst', 'Accountant', 'HR executive', 'Digital marketing executive', 'Sales executive']}
          onChange={(terms) => set({ ...answers, terms })} />}
        {q === 'place' && <Places list={answers.places} onChange={(places) => set({ ...answers, places })} />}
        {q === 'experience' && (
          <>
            <Years years={answers.years} onChange={(years) => set({ ...answers, years })} />
            <div className="options">{[0, 1, 3, 5, 8].map((n) => <button key={n} type="button" className="chip" aria-pressed={answers.years === n} onClick={() => set({ ...answers, years: n })}>{yearsText(n)}</button>)}</div>
          </>
        )}
        {q === 'pay' && <PayRange min={answers.min_pay} target={answers.target_pay} onChange={(min_pay, target_pay) => set({ ...answers, min_pay, target_pay })} />}
        {q === 'when' && (
          <div className="options two">
            {[[true, 'Every morning at 8'], [false, 'Only when I ask']].map(([v, text]) => (
              <button key={String(v)} type="button" className="chip" style={{ minHeight: 52, padding: '0 20px' }} aria-pressed={answers.asked === 5 ? answers.daily === v : undefined}
                onClick={() => next({ ...answers, daily: v as boolean })}>{text as string}</button>
            ))}
          </div>
        )}
        {wrong && <p className="wrong" role="alert">{wrong}</p>}
        {q !== 'when' && <div className="row between"><span className="small muted">{q === 'job' ? 'One to three titles work best' : ''}</span><Button look="accent" onClick={() => next()}>Next<Icon name="go" /></Button></div>}
      </motion.div>
    </>
  )
}

const stages = ['Reading your résumé', 'Writing your profile', 'Making the PDF']

function Build({ view }: { view: SetupView }) {
  return (
    <ul className="stack" style={{ gap: 14 }} aria-live="polite">
      {stages.map((s, i) => (
        <li key={s} className="row" style={{ opacity: i > view.stage ? 0.55 : 1, fontWeight: i === view.stage ? 600 : 400 }}>
          <span className={i < view.stage ? 't-good' : 't-accent'} style={{ width: 22 }}>{i < view.stage ? <Icon name="ok" size={20} /> : i === view.stage ? <Spinner size={20} /> : null}</span>{s}
        </li>
      ))}
    </ul>
  )
}

function WordsInstead({ onSent, onBack }: { onSent: () => void; onBack: () => void }) {
  const act = useAction()
  const [form, setForm] = useState({ name: '', contact: '', about: '' })
  const field = (k: keyof typeof form) => ({ value: form[k], onChange: (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value }) })
  const wrong = (k: string) => act.error?.fields[k] && <span className="wrong" role="alert">{act.error.fields[k]}</span>
  return (
    <motion.form className="card stack" style={{ width: '100%', gap: 18, padding: 28 }} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
      onSubmit={(e) => {
        e.preventDefault()
        void act.run(async () => {
          await call('setup/words', form)
          onSent()
        })
      }}>
      <div><h2>No résumé? Tell us in your own words</h2><p className="muted">We make a simple résumé from this, and add nothing you did not write.</p></div>
      <label className="field"><span>Your name</span><input className="input" autoComplete="name" autoFocus {...field('name')} />{wrong('name')}</label>
      <label className="field"><span>Email and phone for the résumé</span><input className="input" autoComplete="off" placeholder="Optional" {...field('contact')} /></label>
      <label className="field"><span>Your work, studies and skills</span>
        <textarea className="input" rows={7} {...field('about')} placeholder={'For example:\nAccounts assistant at a textile shop in Surat, June 2023 to now. I do billing in Tally, GST returns and salaries for 12 people.\nB.Com, 2023.\nSkills: Tally, Excel, GST.'} />{wrong('about')}</label>
      {act.error && !Object.keys(act.error.fields).length && <p className="wrong" role="alert">{act.error.message}</p>}
      <div className="row between"><Button onClick={onBack}>I have a file</Button><Button type="submit" look="accent" busy={act.busy}>Continue<Icon name="go" /></Button></div>
    </motion.form>
  )
}

function Drop({ onFile, busy, file, error }: { onFile: (f: File) => void; busy: boolean; file: string; error: string }) {
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const drag = (on: boolean) => (e: DragEvent) => {
    e.preventDefault()
    setOver(on)
  }
  return (
    <div className={`drop ${over ? 'over' : ''}`} onDragOver={drag(true)} onDragLeave={drag(false)}
      onDrop={(e) => {
        drag(false)(e)
        if (e.dataTransfer.files[0]) onFile(e.dataTransfer.files[0])
      }}>
      <label>
        <svg width="30" height="36" viewBox="0 0 44 54" aria-hidden="true" fill="none" strokeLinecap="round" strokeLinejoin="round">
          <path d="M4 4h24l12 12v34H4zM28 4v12h12" stroke={file ? 'var(--safe)' : 'var(--edge)'} strokeWidth="2" />
          <path d={file ? 'M14 32l6 6 11-12' : 'M22 40V24M15 31l7-7 7 7'} stroke={file ? 'var(--safe)' : 'var(--accent)'} strokeWidth="2.8" />
        </svg>
        <span className="stack grow"><strong className={file ? 'cut' : ''} style={{ fontSize: 17, lineHeight: 1.3 }}>{file || 'Drop your résumé, or choose a file'}</strong>
          <span className={`small ${error ? 'wrong' : 'muted'}`} role={error ? 'alert' : undefined}>{error || (file ? 'Tap to use a different file' : 'PDF, Word or text, up to 5 MB. LinkedIn’s “Save to PDF” works too.')}</span></span>
        <input ref={input} type="file" className="sr" accept=".pdf,.docx,.txt,.md" onChange={(e) => {
          if (e.target.files?.[0]) onFile(e.target.files[0])
          e.target.value = ''
        }} />
      </label>
      {!file && <Button look="accent" big busy={busy} onClick={() => input.current?.click()}>Choose file</Button>}
    </div>
  )
}

const lookOf = (a: Answers) => ({ terms: a.terms, places: a.places, years: a.years ?? 0, min_pay: a.min_pay, target_pay: a.target_pay })

export function SetupScreen({ boot }: { boot: Boot }) {
  const { data: view, error, load, setData } = useData<SetupView>('setup')
  const reload = useReload()
  const replacing = boot.ready && new URLSearchParams(location.search).has('replace')
  const [answers, setAnswers] = useState<Answers>(() => {
    try {
      return { ...blank, ...JSON.parse(sessionStorage.getItem(KEEP) ?? '{}') }
    } catch {
      return blank
    }
  })
  const [inWords, setInWords] = useState(false)
  const [reading, setReading] = useState(false)
  const [fileError, setFileError] = useState('')
  const [changeAi, setChangeAi] = useState(false)
  const build = useAction()
  const { data: jobs } = useData<JobsView>(view?.done ? 'jobs' : null)
  const search = useSearch(jobs?.search)
  const searched = useRef(false)

  const set = (a: Answers) => {
    setAnswers(a)
    sessionStorage.setItem(KEEP, JSON.stringify(a))
  }

  // When replacing a résumé, the old answers are the starting point.
  useEffect(() => {
    if (!replacing || answers.terms.length) return
    call<Look>('settings').then((s) => set({ ...blank, terms: s.terms, places: s.places, years: s.years, min_pay: s.min_pay, target_pay: s.target_pay, daily: boot.daily.on, asked: 5 }), () => {})
  }, []) // eslint-disable-line

  const take = async (file: File) => {
    setFileError(file.size > MOST ? 'That file is over 5 MB. Try a PDF without large pictures.' : '')
    if (file.size > MOST) return
    setReading(true)
    const least = new Promise((r) => setTimeout(r, 900)) // long enough to see what is happening
    try {
      const got = await call<SetupView>('setup/file', file, { headers: { 'X-File-Name': encodeURIComponent(file.name) } })
      await least
      fillIn(got)
    } catch (e) {
      setFileError((e as Error).message)
    }
    setReading(false)
  }
  const fillIn = (got: SetupView) => {
    setData(got)
    const f = got.found
    if (f && !answers.asked) set({ ...answers, terms: f.roles.slice(0, 1), places: f.places, years: f.years })
  }

  const start = async () => {
    const ok = await build.run(async () => {
      setData(await call<SetupView>('setup/build', lookOf(answers)))
    })
    if (ok) await call('settings/daily', { on: answers.daily, time: boot.daily.time }).catch(() => {})
  }
  const five = answers.asked >= 5
  const canBuild = !!view?.file && five && !!view.ai_ok && !view.running && !view.done && !view.error

  // Nothing is left to ask, so the profile starts by itself.
  const started = useRef(false)
  useEffect(() => {
    if (!canBuild || started.current) return
    started.current = true
    void start()
  }, [canBuild]) // eslint-disable-line

  if (error && !view) return <div className="setup"><Trouble text={error.message} again={load} /></div>
  if (!view) return <div className="setup"><Bones heights={[200, 84]} /></div>

  const firstSearch = async () => {
    searched.current = await findJobs()
  }
  const finish = async () => {
    sessionStorage.removeItem(KEEP)
    await reload()
    go('/', true)
  }
  const has = !!view.file && !reading
  const found = jobs && !search.running && searched.current ? jobs.jobs.length : null

  return (
    <div className="setup">
      <div className="row between" style={{ width: '100%' }}>
        <span className="brand"><Logo />cv-flow</span>
        {replacing ? <Button look="bare" onClick={() => go('/resumes')}>Cancel</Button>
          : <span className="small muted row" style={{ gap: 6 }}><span className="t-good"><Icon name="lock" size={14} /></span>{boot.web ? 'Stays on your server' : 'Stays on this computer'}</span>}
      </div>
      <motion.header layout="position" className="lead" style={has ? { paddingBottom: 18 } : undefined}>
        <motion.h1 {...riseAt(0)}>{replacing ? 'A new résumé' : 'Fewer, better applications.'}</motion.h1>
        {!has && <motion.p {...riseAt(1)}>{replacing ? 'We read the new file and write your master résumé again. Résumés you already tailored are kept.'
          : 'Give us your résumé. You get a short list of real jobs that fit, with scams and stale posts taken out. You apply yourself.'}</motion.p>}
      </motion.header>

      {inWords && !has ? <WordsInstead onBack={() => setInWords(false)} onSent={async () => {
        fillIn(await call<SetupView>('setup'))
        setInWords(false)
      }} /> : (
        <motion.div layout="position" style={{ width: '100%' }} {...riseAt(2)}>
          <Drop onFile={(f) => void take(f)} busy={reading} file={has && !fileError ? view.file : ''} error={fileError} />
        </motion.div>
      )}
      {!has && !reading && !inWords && (
        <button type="button" className="link" style={{ marginTop: 18 }} onClick={() => setInWords(true)}>No résumé? Write a few lines instead</button>
      )}

      {!has && !reading && !replacing && <Beats />}

      {(has || reading) && (
        <div className="thread">
          {reading ? <Step icon="file" state="busy" title="Reading your résumé" sub={boot.web ? 'On your server, without AI' : 'On this computer, without AI'}><Reading /></Step> : view.found && (
            <Step icon="file" state="ok" title={view.found.name ? `Hello, ${view.found.name.split(' ')[0]}` : 'Your résumé is read'} sub="This is what we could see. You can correct it below."><Found found={view.found} /></Step>
          )}
          {has && (view.done || view.running) && answers.asked > 0 && (
            <Step icon="ask" state="ok" title="What you want"><div className="options">
              {questions.map((q) => <span key={q} className="chip" style={{ minHeight: 34, background: 'var(--press)' }}>{summary(q, answers)}</span>)}</div></Step>
          )}
          {has && !view.done && !view.running && (
            <Step icon="ask" state={five ? 'ok' : 'now'} title={five ? 'What you want' : 'Five quick ones'} sub={five ? 'Tap one to change it' : 'Tap your answers, then we look'}>
              <Five answers={answers} set={set} found={view.found} />
            </Step>
          )}
          {has && five && !view.running && !view.done && (!view.ai_ok || changeAi) && (
            <Step icon="key" state="now" title="Connect an AI service" sub="It reads the posts and writes your résumé. You use your own free key, so there is nothing to pay us.">
              <ServiceForm services={view.services} onDone={async (name) => {
                toast(`${name} is connected`)
                setChangeAi(false)
                started.current = false
                setData(await call<SetupView>('setup'))
              }} />
            </Step>
          )}
          {(view.running || build.busy) && <Step icon="gear" state="busy" title="Building your profile" sub="One to three minutes. You can leave this open."><Build view={view} /></Step>}
          {has && five && !view.running && !view.done && (view.error || build.error) && (
            <Step icon="care" state="now" title="That did not finish" sub={view.error || build.error?.message}>
              <p className="muted">Nothing is lost. Try again, or change the service.</p>
              <div className="row wrap"><Button look="accent" onClick={start} busy={build.busy}>Try again</Button><Button onClick={() => setChangeAi(true)}>Change AI service</Button></div>
            </Step>
          )}
          {view.done && (
            <Step icon="file" state="ok" title="Your profile is ready" sub={view.notes.length ? 'Please check these when you have a minute' : 'Nothing needs your attention'}>
              {view.notes.length > 0 && <ul className="bullets">{view.notes.slice(0, 6).map((n) => <li key={n}><span>{n}</span></li>)}</ul>}
              <div className="row wrap"><a className="btn" href="/api/resumes/master/pdf" download><Icon name="save" />Save the PDF</a>
                {replacing && <Button look="accent" onClick={finish}>Done</Button>}</div>
            </Step>
          )}
          {view.done && !replacing && (
            <Step icon="find" state={search.running ? 'busy' : found ? 'ok' : 'now'} title={search.running ? 'Looking for jobs' : found === null ? 'Your first search' : found ? `${found} worth your time` : 'Nothing this time'}
              sub={search.running ? searchLine(search) : found === null ? '2 to 5 minutes. Real posts, checked one by one.' : found ? undefined : 'Your filters may be tight. You can see what was taken out.'}>
              {search.running ? (
                <>
                  <div className="progress"><motion.i initial={false} animate={{ scaleX: searchProgress(search) }} transition={{ duration: 0.5 }} /></div>
                  <div style={{ margin: '4px 0' }}><SmallSieve search={search} /></div>
                  <LiveFeed search={search} most={4} />
                  <Button onClick={finish}>Watch it on the big screen</Button>
                </>
              ) : found === null ? (
                <div className="row wrap"><Button look="accent" big icon="find" onClick={firstSearch}>Find jobs</Button><Button look="bare" onClick={finish}>Later</Button></div>
              ) : <div><Button look="accent" big onClick={finish}>{found ? 'See your shortlist' : 'See what was taken out'}<Icon name="go" /></Button></div>}
            </Step>
          )}
        </div>
      )}
      {has && !view.running && !view.done && !answers.asked && <p className="small muted" style={{ marginTop: 18 }}>We can’t promise a job. We clear the noise, so your time goes to the right ones.</p>}
    </div>
  )
}

const SmallSieve = ({ search }: { search: ReturnType<typeof useSearch> }) => (
  <div style={{ zoom: 0.82 }}><Sieve counts={search.trays ?? {}} checked={search.checked ?? null} kept={search.passed ?? 0} live={search} label="Passed" /></div>
)

function Beats() {
  const beats: [string, string][] = [['Every morning', 'New posts, company sites first.'], ['Sieved', 'Scams, reposts and poor fits come out.'], ['Yours to send', 'A résumé for each job. You apply.']]
  return (
    <div style={{ width: '100%', marginTop: 44 }}>
      <svg viewBox="0 0 760 90" width="100%" aria-hidden="true" fill="none" strokeLinecap="round">
        <path d="M170 42H330M430 42H590" stroke="var(--edge)" strokeWidth="2" strokeDasharray="5 6" />
        <g fill="var(--paper)"><rect x="92" y="14" width="56" height="38" rx="6" transform="rotate(-9 120 33)" /><rect x="104" y="22" width="56" height="38" rx="6" stroke="var(--line)" /></g>
        <path d="M114 34h34M114 42h24M114 50h28" stroke="var(--mist)" strokeWidth="3" />
        {[10, 24, 38, 52].map((y) => <rect key={y} x="344" y={y} width="72" height="8" rx="3" fill="var(--ink)" opacity=".2" />)}
        <path d="M364 70v10a5 5 0 005 5h22a5 5 0 005-5V70" stroke="var(--scam-edge)" strokeWidth="2" />
        <motion.rect x="370" y="58" width="20" height="13" rx="3" fill="var(--scam-soft)" animate={{ y: [-16, 10, 10], rotate: [0, 12, 12], opacity: [0, 1, 0] }} transition={{ duration: 3, repeat: Infinity, times: [0, 0.4, 1] }} />
        <rect x="606" y="6" width="62" height="78" rx="7" fill="var(--paper)" stroke="var(--line)" />
        <path d="M618 22h38M618 34h28M618 46h34M618 58h24" stroke="var(--mist)" strokeWidth="3" /><path d="M618 70h30" stroke="var(--accent)" strokeWidth="3" />
      </svg>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 16, textAlign: 'center', marginTop: 12 }}>
        {beats.map(([t, s], i) => <motion.div key={t} {...riseAt(i + 3)}><h3>{t}</h3><p className="small" style={{ color: 'var(--ink2)', marginTop: 4 }}>{s}</p></motion.div>)}
      </div>
    </div>
  )
}

