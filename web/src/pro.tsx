// The Pro page, and the place where the separate Pro add-on puts its screens.
import * as motionLib from 'motion/react'
import { motion } from 'motion/react'
import * as React from 'react'
import { type ComponentType, type FormEvent, useEffect, useState, useSyncExternalStore } from 'react'
import * as jsx from 'react/jsx-runtime'
import * as api from './api'
import type { Boot, SettingsView } from './api'
import { go, Link } from './nav'
import * as nav from './nav'
import * as ui from './ui'
import { Button, Confirm, Icon, Out, riseAt, toast, useReload } from './shared'
import * as words from './words'

export interface AddOn {
  pages: { path: string; label: string; icon: ui.IconName; screen: ComponentType<{ boot: Boot }> }[]
  slots?: Partial<Record<'home' | 'job' | 'resume', ComponentType<Record<string, unknown>>>>
}

let addOn: AddOn | null = null
let asked = ''
let failed = false
const watchers = new Set<() => void>()
const tell = () => watchers.forEach((w) => w())

/** Loads the add-on's screens once Pro is on. It shares this page's React and parts. */
export function loadAddOn(pro: Boot['pro']) {
  const want = pro.on && pro.ui ? pro.version : ''
  if (want === asked) return
  asked = want
  addOn = null
  failed = false
  tell()
  if (!want) return
  Object.assign(window, { cvflow: { React, jsx, motion: motionLib, api, ui, nav, words } })
  const address = `/ext/pro.js?v=${encodeURIComponent(want)}`
  import(/* @vite-ignore */ address).then(
    (m: { default: AddOn }) => {
      addOn = m.default
      tell()
    },
    () => {
      failed = true
      tell()
    },
  )
}

export const useAddOn = () =>
  useSyncExternalStore(
    (w) => (watchers.add(w), () => watchers.delete(w)),
    () => addOn,
  )

export function ProSlot({ name, ...props }: { name: 'home' | 'job' | 'resume' } & Record<string, unknown>) {
  const Part = useAddOn()?.slots?.[name]
  return Part ? <Part {...props} /> : null
}

// What Pro adds, shown as small moving pictures. The names in them are made up.

const Board = () => (
  <div className="demo" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
    {['Saved', 'Applied', 'Interview'].map((t) => <div key={t} className="small muted" style={{ background: 'var(--press)', borderRadius: 10, padding: 8 }}>{t}</div>)}
    <motion.div className="card small" style={{ position: 'absolute', left: 20, top: 44, padding: '8px 10px', borderRadius: 10, width: '28%' }}
      animate={{ x: ['0%', '0%', '112%', '112%', '0%'] }} transition={{ duration: 6, repeat: Infinity, times: [0, 0.2, 0.35, 0.85, 1], ease: 'easeInOut' }}>
      <strong>Example Co</strong></motion.div>
  </div>
)
const Watch = () => (
  <div className="demo stack" style={{ gap: 6 }}>
    {['Example Co', 'Sample Labs', 'Demo Ltd'].map((c, i) => (
      <div key={c} className="row between small" style={{ padding: '5px 10px', borderRadius: 8, background: i ? 'var(--press)' : 'var(--accent-wash)' }}>
        <span style={{ fontWeight: 500 }}>{c}</span><span className={i ? 'muted' : 't-accent'}>{i ? 'Watching' : 'New role'}</span></div>
    ))}
  </div>
)
const Note = () => {
  const text = 'Hi, I saw the analyst role and wanted to say hello.'
  const [n, setN] = useState(0)
  const calm = motionLib.useReducedMotionConfig()
  useEffect(() => {
    if (calm) return setN(text.length)
    const t = setInterval(() => setN((x) => (x + 1) % (text.length + 30)), 70)
    return () => clearInterval(t)
  }, [calm])
  return (
    <div className="demo stack" style={{ gap: 10 }}>
      <div className="row small" style={{ gap: 6 }}><span className="chip" style={{ minHeight: 26, background: 'var(--strong)', color: 'var(--on-strong)', fontSize: 12 }}>Email</span><span className="chip" style={{ minHeight: 26, fontSize: 12 }}>LinkedIn</span></div>
      <p className="small" aria-label={text}>{text.slice(0, n)}<span style={{ borderRight: '2px solid var(--accent)' }} /></p>
    </div>
  )
}
const Funded = () => (
  <div className="demo stack" style={{ gap: 6 }}>
    {['A startup raised this week', 'Its careers page', 'Watch it'].map((t, i) => (
      <motion.div key={t} className="small" style={{ padding: '6px 10px', borderRadius: 8, background: 'var(--press)' }}
        animate={{ opacity: [0.4, 1, 1, 0.4] }} transition={{ duration: 4.5, repeat: Infinity, delay: i * 0.5 }}>{t}</motion.div>
    ))}
  </div>
)
const Designs = () => (
  <div className="demo row" style={{ justifyContent: 'center', gap: 16 }}>
    {[0, 1].map((i) => (
      <motion.svg key={i} width="62" height="84" viewBox="0 0 62 84" animate={{ y: [0, -5, 0] }} transition={{ duration: 3.2, repeat: Infinity, delay: i * 0.6 }}>
        <rect width="62" height="84" rx="5" fill="var(--sheet)" />
        <path d={i ? 'M8 12h24M8 24h46M8 31h40M8 44h46M8 51h30M8 64h44' : 'M19 12h24M8 24h20M34 24h20M8 32h20M34 32h20M8 40h20M34 48h20'} stroke="#9AA7B3" strokeWidth="3" strokeLinecap="round" />
      </motion.svg>
    ))}
    <span className="chip" style={{ background: 'var(--press2)' }}>.docx</span>
  </div>
)
const Free = () => (
  <div className="demo row" style={{ justifyContent: 'center', gap: 5 }}>
    {Array.from({ length: 12 }, (_, i) => (
      <motion.i key={i} style={{ width: 9, height: 40, borderRadius: 4, background: 'var(--accent)' }}
        animate={{ scaleY: [0.5, 1, 0.5] }} transition={{ duration: 2.4, repeat: Infinity, delay: i * 0.12 }} />
    ))}
  </div>
)

const perks = [
  { name: 'Application board', text: 'Move jobs from saved to offer. It tells you when to follow up.', Demo: Board },
  { name: 'A note to the hiring team', text: 'A short email and a LinkedIn note, written from your résumé. You send them.', Demo: Note },
  { name: 'Company watchlist', text: 'Follow companies and see their new roles that fit you.', Demo: Watch },
  { name: 'Recently funded', text: 'Startups that just raised money often hire next.', Demo: Funded },
  { name: 'Word files and designs', text: 'For forms that do not take a PDF, and two more résumé designs.', Demo: Designs },
  { name: 'No daily limits', text: 'Every matching job, as many searches and résumés as your AI key allows.', Demo: Free },
]

function Activate({ onDone }: { onDone: () => void }) {
  const act = api.useAction()
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    void act.run(async () => {
      await api.call('pro/activate', { payment: form.get('payment'), email: form.get('email') })
      toast('Pro is on.')
      onDone()
    })
  }
  return (
    <form className="card stack" style={{ gap: 14 }} onSubmit={send}>
      <div><h3>I have paid</h3><p className="small muted">The payment ID is on your receipt.</p></div>
      <label className="field"><span>Payment ID</span><input className="input" name="payment" required autoComplete="off" /></label>
      <label className="field"><span>Email you paid with</span><input className="input" name="email" type="email" required autoComplete="email" /></label>
      {act.error && <p className="wrong" role="alert">{act.error.message}</p>}
      <Button type="submit" look="strong" busy={act.busy}>Turn on Pro</Button>
    </form>
  )
}

const answers = [
  ['Does Pro get me a job?', 'No one can promise that. It saves time and helps you reach the right person.'],
  ['Does it apply for me?', 'Never. Notes are drafts, and you send them yourself.'],
  ['Do I still need my own AI key?', 'Yes. Pro does not change who runs the AI.'],
  ['What happens to Free?', 'It stays, with everything it does now.'],
]

export function ProScreen({ boot }: { boot: Boot }) {
  const reload = useReload()
  const addon = useAddOn()
  const { data } = api.useData<SettingsView>('settings')
  const [asking, setAsking] = useState(false)
  const { pro } = boot
  const until = data?.pro_until
  const remove = async () => {
    await api.call('pro/remove', {}).catch((e) => toast(api.message(e)))
    setAsking(false)
    await reload()
  }
  return (
    <div className="pro">
      <div className="stack" style={{ gap: 18 }}>
        <div className="stack" style={{ gap: 10 }}>
          {!pro.on && !pro.on_sale && <span className="label" style={{ color: 'var(--pro)' }}>Coming soon</span>}
          <h1 style={{ fontSize: 48 }}>{pro.on ? 'Pro is on' : 'cv-flow Pro'}</h1>
          <p style={{ fontSize: 17, color: 'var(--ink2)' }}>{pro.on
            ? until === 'forever' ? 'Yours to keep.' : until ? `Valid until ${until}.` : ''
            : 'For when you apply in earnest. Free stays free.'}</p>
        </div>
        {pro.error && <div className="note care">{pro.error}</div>}
        {failed && <div className="note care">The Pro screens could not be loaded. Restart cv-flow, and install Pro again if that does not help.</div>}
        {pro.on ? (
          <>
            {addon?.pages.map((p) => <Link key={p.path} className="btn strong big" to={p.path}><Icon name={p.icon} />{p.label}</Link>)}
            <Button look="bare" onClick={() => setAsking(true)}>Remove from this computer</Button>
          </>
        ) : (
          <>
            <div className="stack" style={{ gap: 8 }}>
              <div className="price"><div><strong>Once</strong><p className="small muted">Yours to keep</p></div><span className="display" style={{ fontSize: 30 }}>₹999</span></div>
              <div className="price"><div><strong>3 months</strong><p className="small muted">For a focused search. It does not renew.</p></div><span className="display" style={{ fontSize: 30 }}>₹499</span></div>
            </div>
            {pro.on_sale ? (
              <><Out href={pro.buy_url} className="btn strong big">Buy Pro<Icon name="out" /></Out><Activate onDone={() => void reload()} /></>
            ) : <p className="note">It is not on sale yet. When it is, you will see it here.</p>}
          </>
        )}
        <div className="stack" style={{ gap: 12, borderTop: '1px solid var(--line)', paddingTop: 18 }}>
          <span className="label">Straight answers</span>
          {answers.map(([q, a]) => <p key={q} style={{ fontSize: 14 }}><strong>{q}</strong> {a}</p>)}
        </div>
      </div>
      <div className="minis" style={{ gap: 14 }}>
        {perks.map(({ name, text, Demo }, i) => (
          <motion.section key={name} className="card stack" style={{ gap: 12 }} {...riseAt(i)}>
            <div aria-hidden="true"><Demo /></div>
            <div><h3>{name}</h3><p className="muted" style={{ marginTop: 4, fontSize: 14 }}>{text}</p></div>
          </motion.section>
        ))}
      </div>
      {asking && <Confirm title="Remove Pro?" yes="Remove" onYes={() => void remove()} onClose={() => setAsking(false)}>
        <p>Pro is taken off this computer. Your jobs and your board are kept, and your licence still works on another computer.</p></Confirm>}
      {pro.on && !addon && !failed && <span className="sr" role="status">Loading Pro</span>}
    </div>
  )
}

export const openPro = () => go('/pro')
