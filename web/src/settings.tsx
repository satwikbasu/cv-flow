// Settings, as tiles.
import { motion } from 'motion/react'
import { useState } from 'react'
import { type Boot, call, disconnect, type Look, message, type SettingsView, useAction, useData } from './api'
import { LookForm } from './look'
import { go, Link } from './nav'
import { ServiceForm } from './service'
import { Allowance, Bones, Button, Confirm, Icon, Out, Over, PayLine, riseAt, toast, Toggle, Trouble, useReload } from './shared'
import { lakh, listText, scaleTop, yearsText } from './words'

const tile = (i: number, wide = '') => ({ className: `tile ${wide}`, ...riseAt(i) })

function LookFor({ s, load }: { s: SettingsView; load: () => void }) {
  const [edit, setEdit] = useState<Look | null>(null)
  const act = useAction()
  const pay = s.min_pay || s.target_pay ? `${s.min_pay ? lakh(s.min_pay).replace(' lakh', '') : '₹0'} to ${lakh(s.target_pay)}` : 'Any pay'
  const save = () => act.run(async () => {
    await call('settings/look', edit)
    toast('Saved. The next search uses this.')
    setEdit(null)
    load()
  })
  return (
    <motion.section {...tile(0, 'w4')}>
      <div className="row between"><h2>What to look for</h2><Button onClick={() => setEdit({ terms: s.terms, places: s.places, years: s.years, min_pay: s.min_pay, target_pay: s.target_pay })}>Edit</Button></div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 20 }}>
        <div className="stack" style={{ gap: 8 }}><span className="small muted">Jobs</span><div className="options">{s.terms.map((t) => <span key={t} className="chip" style={{ background: 'var(--press)', minHeight: 34 }}>{t}</span>)}</div></div>
        <div className="stack" style={{ gap: 8 }}><span className="small muted">Places</span><strong style={{ fontWeight: 500 }}>{listText(s.places)}</strong></div>
        <div className="stack" style={{ gap: 8 }}><span className="small muted">Pay and experience</span><strong style={{ fontWeight: 500 }}>{pay} · {yearsText(s.years)}</strong>
          <PayLine pay={null} range={{ min: s.min_pay, target: s.target_pay }} top={scaleTop(s.target_pay)} /></div>
      </div>
      {edit && (
        <Over label="What to look for" onClose={() => setEdit(null)}>
          <div className="dialog" style={{ width: 'min(760px, 100%)' }}><h2>What to look for</h2>
            <LookForm look={edit} onChange={setEdit} errors={act.error?.fields} />
            {act.error && !Object.keys(act.error.fields).length && <p className="wrong" role="alert">{act.error.message}</p>}
            <div className="row" style={{ justifyContent: 'flex-end' }}><Button onClick={() => setEdit(null)}>Cancel</Button><Button look="accent" busy={act.busy} onClick={save}>Save</Button></div></div>
        </Over>
      )}
    </motion.section>
  )
}

const siteNote: Record<string, string> = { feeds: 'Hiring pages of companies, checked first', linkedin: 'Wide, and often blocks', indeed: 'Many fields', naukri: 'The most jobs in India' }

function Where({ s, load }: { s: SettingsView; load: () => void }) {
  const [asking, setAsking] = useState<SettingsView['sites'][number] | null>(null)
  const act = useAction()
  const flip = (id: string, on: boolean) => act.run(async () => {
    setAsking(null)
    await call('settings/site', { id, on })
    load()
  })
  return (
    <motion.section {...tile(2)}>
      <h2>Where to look</h2>
      <div className="stack" style={{ gap: 6 }}>
        {s.sites.map((x) => (
          <Toggle key={x.id} on={x.on} disabled={act.busy} onChange={(on) => (on && x.risky && !x.warned ? setAsking(x) : void flip(x.id, on))}>
            {x.name}<span className="small muted" style={{ display: 'block', fontWeight: 400 }}>{siteNote[x.id]}</span></Toggle>
        ))}
      </div>
      {act.error && <p className="wrong" role="alert">{act.error.message}</p>}
      {asking && <Confirm title={`Search ${asking.name} too?`} yes="Turn on" onClose={() => setAsking(null)} onYes={() => void flip(asking.id, true)}>
        <p>{asking.name} does not allow automated searches in its terms. It may block your connection for a while.</p><p>Searches run from your own internet connection, so this is your choice.</p></Confirm>}
    </motion.section>
  )
}

function Service({ s, load }: { s: SettingsView; load: () => void }) {
  const [open, setOpen] = useState(false)
  const test = useAction()
  const [good, setGood] = useState(false)
  return (
    <motion.section {...tile(1)}>
      <h2>AI service</h2>
      <div className="row" style={{ alignItems: 'flex-start' }}><span style={{ width: 10, height: 10, borderRadius: 5, marginTop: 7, background: s.ai.connected ? 'var(--safe)' : 'var(--scam-edge)' }} />
        <div className="grow"><strong style={{ fontWeight: 500 }}>{s.ai.name}</strong><p className="small muted">{test.error ? test.error.message : good ? 'It works. Tested just now.' : s.ai.connected ? 'Connected' : 'Not connected'}</p></div></div>
      <div className="row" style={{ marginTop: 'auto', gap: 8 }}><Button className="grow" onClick={() => setOpen(true)}>Change</Button>
        <Button className="grow" busy={test.busy} disabled={!s.ai.connected} onClick={async () => setGood(await test.run(() => call('settings/ai/check', {})))}>Test it</Button></div>
      {open && <Over label="AI service" onClose={() => setOpen(false)}><div className="dialog" style={{ width: 'min(560px, 100%)' }}><div className="row between"><h2>AI service</h2><Button look="bare" className="square" aria-label="Close" onClick={() => setOpen(false)}><Icon name="x" /></Button></div>
        <ServiceForm services={s.services} start={s.ai.id} done="Test and save" onDone={(name) => {
          toast(`${name} is connected`)
          setOpen(false)
          load()
        }} /></div></Over>}
    </motion.section>
  )
}

function Daily({ boot }: { boot: Boot }) {
  const reload = useReload()
  const [time, setTime] = useState(boot.daily.time)
  const save = async (on: boolean, at: string) => {
    if (!at) return
    try {
      await call('settings/daily', { on, time: at })
      await reload()
    } catch (e) {
      toast(message(e))
    }
  }
  return (
    <motion.section {...tile(3)}>
      <h2>Daily search</h2>
      <Toggle on={boot.daily.on} onChange={(on) => void save(on, time)}>Search on its own each day</Toggle>
      <label className="field"><span>At</span><input className="input" type="time" style={{ maxWidth: 170, fontWeight: 600, fontSize: 20 }} value={time} onChange={(e) => setTime(e.target.value)} onBlur={() => time !== boot.daily.time && void save(boot.daily.on, time)} /></label>
      <p className="small muted">{boot.web ? 'It runs on your server.' : 'cv-flow must be open. If it was closed at that time, it searches when you open it.'}{boot.pro.on ? '' : ' It uses one of your daily searches.'}</p>
    </motion.section>
  )
}

function Looks({ boot }: { boot: Boot }) {
  const reload = useReload()
  const save = async (change: object) => {
    await call('settings/looks', change).catch((e) => toast(message(e)))
    await reload()
  }
  const paint = { light: '#e9eef1', dark: '#10161c', system: 'linear-gradient(90deg, #e9eef1 50%, #10161c 50%)' }
  return (
    <motion.section {...tile(4)}>
      <h2>Appearance</h2>
      <div className="looks" role="group" aria-label="Colours">
        {([['light', 'Light'], ['dark', 'Dark'], ['system', 'Auto']] as const).map(([id, name]) => (
          <button key={id} type="button" className="lookbtn" aria-pressed={boot.theme === id} onClick={() => void save({ theme: id })}><i style={{ background: paint[id] }} />{name}</button>
        ))}
      </div>
      <Toggle on={boot.calm} onChange={(calm) => void save({ calm })}>Less motion<span className="small muted" style={{ display: 'block', fontWeight: 400 }}>Fades instead of movement</span></Toggle>
    </motion.section>
  )
}

function Yours({ s, boot }: { s: SettingsView; boot: Boot }) {
  return (
    <motion.section {...tile(5, 'w4')}>
      <div className="row wrap" style={{ gap: 24 }}>
        <svg width="66" height="56" viewBox="0 0 66 56" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><rect x="3" y="3" width="60" height="40" rx="6" /><path d="M33 43v8M22 52h22" /><path d="M26 22h14v11H26zM29 22v-3a4 4 0 018 0v3" stroke="var(--safe)" /></svg>
        <div className="stack grow" style={{ gap: 6, flexBasis: 280 }}><h2>Your data</h2>
          <p style={{ color: 'var(--ink2)', fontSize: 14 }}>Your résumé, profile, searches and key are on {boot.web ? 'your server' : 'this computer'}. Only job posts and your profile go to the AI service you chose.</p>
          <p className="small muted" style={{ userSelect: 'all' }}>{s.folder}</p></div>
        <div className="stack" style={{ gap: 8 }}><a className="btn" href="/api/export" download>Export my data</a>
          {!boot.web && <Button onClick={() => call('open-folder', {}).catch((e) => toast(message(e)))}>Open the folder</Button>}</div>
      </div>
    </motion.section>
  )
}

function StartOver() {
  const [asking, setAsking] = useState(false)
  const reload = useReload()
  const act = useAction()
  return (
    <motion.section {...tile(6)}>
      <h2>Start over</h2><p style={{ color: 'var(--ink2)', fontSize: 14 }}>Deletes your profile, résumés, jobs and history. Your AI key and licence are kept.</p>
      <Button look="danger" style={{ marginTop: 'auto' }} onClick={() => setAsking(true)}>Start over</Button>
      {asking && <Confirm title="Delete everything?" yes="Delete and start over" word="start over" busy={act.busy} error={act.error?.message} onClose={() => setAsking(false)}
        onYes={() => void act.run(async () => {
          await call('start-over', { confirm: 'start over' })
          sessionStorage.clear()
          await reload()
          go('/setup', true)
        })}><p>Your profile, résumés, jobs and history are deleted for good. There is no undo.</p><p><a href="/api/export" download>Export your data first</a> if you may need it.</p></Confirm>}
    </motion.section>
  )
}

export function SettingsScreen({ boot }: { boot: Boot }) {
  const { data: s, error, load } = useData<SettingsView>('settings')
  if (error && !s) return <Trouble text={error.message} again={load} />
  return (
    <>
      <div className="bar"><h1 style={{ fontSize: 30 }}>Settings</h1><div className="row wrap">
        {boot.web && <Button onClick={async () => {
          await call('logout', {}).catch(() => {})
          disconnect()
          location.assign('/')
        }}>Sign out</Button>}
        {boot.can_quit && <Button onClick={async () => {
          disconnect()
          await call('quit', {}).catch(() => {})
          document.body.textContent = 'cv-flow is closed. You can close this tab.'
          document.body.style.padding = '40px'
        }}>Quit cv-flow</Button>}
        <Link className="btn hide-small" to="/pro" style={{ color: 'var(--pro)' }}>{boot.pro.on ? 'Your plan' : 'What Pro will add'}</Link></div></div>
      {!s ? <Bones heights={[180, 280, 160]} /> : (
        <div className="bento">
          <LookFor s={s} load={load} /><Service s={s} load={load} />
          <Where s={s} load={load} /><Daily key={boot.daily.time} boot={boot} /><Looks boot={boot} />
          <Yours s={s} boot={boot} /><StartOver />
          <motion.section {...tile(7, 'w6')} style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 20 }}>
            <p className="small muted grow" style={{ flexBasis: 300 }}>cv-flow {boot.version}. Free software under the AGPL-3.0. It never applies for you. Read every résumé before you send it.</p>
            <div style={{ minWidth: 230 }}><Allowance left={boot.left} /></div>
            <Out href="https://github.com/satwikbasu/cv-flow">GitHub<Icon name="out" /></Out><a className="small" href="/licences.txt" target="_blank">Licences</a>
          </motion.section>
        </div>
      )}
    </>
  )
}
