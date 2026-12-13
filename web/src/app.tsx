// The frame around the screens: sign-in, navigation, the command box and the theme.
import { AnimatePresence, LayoutGroup, motion, MotionConfig } from 'motion/react'
import { type FormEvent, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { type Boot, call, connect, disconnect, type JobsView, onSignedOut, useAction, useData, useLive } from './api'
import { DetailScreen } from './detail'
import { findJobs, JobsScreen } from './jobs'
import { go, jobPath, Link, usePath } from './nav'
import { loadAddOn, ProScreen, useAddOn } from './pro'
import { ResumesScreen } from './resumes'
import { SettingsScreen } from './settings'
import { SetupScreen } from './setup'
import { Button, Icon, type IconName, Logo, Over, ReloadContext, riseAt, soft, Spinner, Toasts } from './shared'
import { TriageScreen } from './triage'
import { initials } from './words'

function Login({ onIn }: { onIn: () => void }) {
  const act = useAction()
  const [shown, setShown] = useState(false)
  const id = useId()
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const password = new FormData(e.currentTarget).get('password')
    void act.run(async () => {
      await call('login', { password })
      onIn()
    })
  }
  return (
    <div className="login">
      <motion.form onSubmit={send} {...riseAt(0)}>
        <div className="stack" style={{ alignItems: 'center', gap: 12 }}><Logo size={44} /><h1>Welcome back</h1><p className="muted">This is your private cv-flow page.</p></div>
        <div className="card stack" style={{ gap: 16, textAlign: 'left' }}>
          <div className="field"><label htmlFor={id}>Password</label>
            <span style={{ position: 'relative' }}><input id={id} className="input" name="password" type={shown ? 'text' : 'password'} autoComplete="current-password" autoFocus required aria-invalid={!!act.error} style={{ paddingRight: 54 }} />
              <button type="button" className="btn bare square" style={{ position: 'absolute', right: 4, top: 4 }} aria-label={shown ? 'Hide the password' : 'Show the password'} onClick={() => setShown(!shown)}><Icon name="eye" /></button></span></div>
          {act.error && <p className="wrong" role="alert">{act.error.message}</p>}
          <Button type="submit" look="strong" big busy={act.busy}>Sign in</Button>
        </div>
        <p className="small muted">Forgot it? On the server, run: cvflow serve --set-password</p>
      </motion.form>
    </div>
  )
}

interface Command {
  label: string
  hint?: string
  run: () => void
}

function Palette({ commands, onClose }: { commands: Command[]; onClose: () => void }) {
  const [query, setQuery] = useState('')
  const [at, setAt] = useState(0)
  const id = useId()
  const found = commands.filter((c) => query.toLowerCase().split(/\s+/).every((w) => c.label.toLowerCase().includes(w)))
  const list = useRef<HTMLUListElement>(null)
  useEffect(() => {
    list.current?.children[at]?.scrollIntoView({ block: 'nearest' })
  }, [at])
  const run = (c: Command | undefined) => {
    if (!c) return
    onClose()
    c.run()
  }
  // Enter can come before the jobs have loaded. Remember it and go as soon as there is a match.
  const early = useRef(false)
  useEffect(() => {
    if (early.current && found[0]) run(found[0])
  })
  return (
    <Over label="Jump to" onClose={onClose} high>
      <div className="palette">
        <div className="ask-line"><Icon name="look" size={18} />
          <input data-first role="combobox" aria-expanded="true" aria-controls={id} aria-activedescendant={found[at] ? `${id}-${at}` : undefined} aria-label="Type a command or a job"
            placeholder="Type a command or a job" value={query} onChange={(e) => {
              setQuery(e.target.value)
              setAt(0)
              early.current = false
            }} onKeyDown={(e) => {
              if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault()
                setAt((at + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % Math.max(1, found.length))
              }
              if (e.key === 'Enter') {
                early.current = !found.length
                run(found[at])
              }
            }} /><kbd>Esc</kbd></div>
        <ul id={id} role="listbox" aria-label="Commands" ref={list}>
          {found.map((c, i) => <li key={c.label} id={`${id}-${i}`} role="option" aria-selected={i === at} onMouseMove={() => setAt(i)} onClick={() => run(c)}><span className="grow cut">{c.label}</span>{c.hint && <span className="small muted">{c.hint}</span>}</li>)}
          {!found.length && <p className="muted" style={{ padding: 16 }}>Nothing with that name.</p>}
        </ul>
      </div>
    </Over>
  )
}

function Frame({ boot, path }: { boot: Boot; path: string }) {
  const addOn = useAddOn()
  const [palette, setPalette] = useState(false)
  const { data: view } = useData<JobsView>(palette ? 'jobs' : null)
  const tabs: { to: string; label: string; icon: IconName; pro?: boolean }[] = [
    { to: '/', label: 'Jobs', icon: 'find' }, { to: '/resumes', label: 'Résumés', icon: 'file' },
    ...(addOn ? addOn.pages.map((p) => ({ to: p.path, label: p.label, icon: p.icon })) : [{ to: '/pro', label: 'Pro', icon: 'board' as const }]),
    { to: '/settings', label: 'Settings', icon: 'gear' },
  ]
  const here = (to: string) => (to === '/' ? ['/', '/triage'].includes(path) || path.startsWith('/job/') : path.startsWith(to))
  const commands = useMemo<Command[]>(() => [
    { label: 'Find jobs', hint: 'F', run: () => { go('/'); void findJobs() } },
    ...(view?.jobs ?? []).map((j) => ({ label: `${j.title} · ${j.company}`, hint: 'Job', run: () => go(jobPath(j.id)) })),
    { label: 'Go through jobs one by one', hint: 'T', run: () => go('/triage') },
    { label: 'Résumés', hint: 'R', run: () => go('/resumes') },
    ...(addOn?.pages ?? []).map((p) => ({ label: p.label, run: () => go(p.path) })),
    { label: 'Settings', hint: 'S', run: () => go('/settings') },
    { label: boot.pro.on ? 'Your plan' : 'What Pro will add', run: () => go('/pro') },
  ], [view, addOn, boot.pro.on])

  useLayoutEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPalette((p) => !p)
        return
      }
      const typing = /INPUT|TEXTAREA|SELECT/.test((e.target as HTMLElement).tagName)
      if (typing || e.ctrlKey || e.metaKey || e.altKey || document.querySelector('[role=dialog]')) return
      const hit = { f: 0, t: '/triage', r: '/resumes', s: '/settings', j: '/' }[e.key.toLowerCase()]
      if (hit === 0) {
        go('/')
        void findJobs()
      } else if (typeof hit === 'string') go(hit)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])

  const part = (n: number) => decodeURIComponent(path.split('/')[n] ?? '')
  const extra = addOn?.pages.find((p) => path.startsWith(p.path))
  const screen = path.startsWith('/job/') ? <DetailScreen id={part(2)} /> : path === '/triage' ? <TriageScreen />
    : path.startsWith('/resumes') ? <ResumesScreen id={part(2) || null} /> : path === '/settings' ? <SettingsScreen boot={boot} />
      : path === '/pro' ? <ProScreen boot={boot} /> : extra ? <extra.screen boot={boot} /> : <JobsScreen boot={boot} />
  return (
    <>
      <a href="#main" className="sr">Skip to the page</a>
      <header className="top">
        <Link to="/" className="brand" aria-label="cv-flow, Jobs"><Logo />cv-flow</Link>
        <LayoutGroup id="tabs"><nav className="tabs" aria-label="Main">
          {tabs.map((t) => <Link key={t.to} to={t.to} aria-current={here(t.to) ? 'page' : undefined}>{here(t.to) && <motion.i className="pill" layoutId="pill" transition={soft} />}<Icon name={t.icon} size={20} /><span>{t.label}</span></Link>)}
        </nav></LayoutGroup>
        <div className="corner">
          <button type="button" className="jump" aria-label="Jump to" onClick={() => setPalette(true)}><Icon name="look" /><span>Jump to</span><kbd>Ctrl K</kbd></button>
          <Link to="/settings" className="face" aria-label={`${boot.person || 'You'}, settings`}>{initials(boot.person) || <Icon name="gear" />}</Link>
        </div>
      </header>
      <motion.div key={path.startsWith('/resumes') ? 'resumes' : path} id="main" className="page" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.18 }}>{screen}</motion.div>
      <AnimatePresence>{palette && <Palette commands={commands} onClose={() => setPalette(false)} />}</AnimatePresence>
    </>
  )
}

export function App() {
  const [boot, setBoot] = useState<Boot | null>(null)
  const [state, setState] = useState<'start' | 'out' | 'in' | 'down'>('start')
  const path = usePath()
  const load = useCallback(async () => {
    try {
      const hello = await call<{ in: boolean }>('hello')
      if (!hello.in) {
        setState('out')
        return
      }
      setBoot(await call<Boot>('boot'))
      setState('in')
      connect()
    } catch {
      setState((s) => (s === 'out' ? s : 'down'))
    }
  }, [])
  useEffect(() => {
    onSignedOut(() => {
      disconnect()
      setBoot(null)
      setState('out')
    })
    void load()
  }, [load])
  useLive((s) => {
    if (!s) void load()
  })
  useEffect(() => {
    const dark = matchMedia('(prefers-color-scheme: dark)')
    const paint = () => {
      const theme = boot?.theme ?? 'system'
      const name = theme === 'system' ? (dark.matches ? 'dark' : 'light') : theme
      document.documentElement.dataset.theme = name
      document.querySelector('meta[name=theme-color]')?.setAttribute('content', name === 'dark' ? '#10161C' : '#E9EEF1')
      document.documentElement.toggleAttribute('data-calm', !!boot?.calm)
    }
    paint()
    dark.addEventListener('change', paint)
    return () => dark.removeEventListener('change', paint)
  }, [boot?.theme, boot?.calm])
  useEffect(() => {
    if (boot) loadAddOn(boot.pro)
  }, [boot?.pro.on, boot?.pro.version]) // eslint-disable-line

  // A finished setup stays on screen until the person moves on from it.
  const setup = !!boot && (path === '/setup' || !boot.ready)
  return (
    <MotionConfig reducedMotion={boot?.calm ? 'always' : 'user'}>
      <ReloadContext value={load}>
        {state === 'out' ? <Login onIn={() => void load()} /> : state === 'down' && !boot ? (
          <div className="login"><div className="stack" style={{ gap: 16, alignItems: 'center', textAlign: 'center' }}><Logo size={44} /><h1 style={{ fontSize: 30 }}>cv-flow is not answering</h1><p className="muted">Start it again, then try once more.</p><Button look="strong" onClick={() => void load()}>Try again</Button></div></div>
        ) : !boot ? <div className="login" role="status" aria-label="Starting"><Spinner size={28} /></div>
          : setup ? <SetupGate boot={boot} /> : <Frame boot={boot} path={path} />}
        <Toasts />
      </ReloadContext>
    </MotionConfig>
  )
}

/** Puts the setup at its own address, so it does not vanish the moment the profile exists. */
function SetupGate({ boot }: { boot: Boot }) {
  useEffect(() => {
    if (location.pathname !== '/setup') go('/setup', true)
  }, [])
  return <SetupScreen boot={boot} />
}

