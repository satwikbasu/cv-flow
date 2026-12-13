// Pick an AI service, paste a key and test it for real.
import { type FormEvent, useState } from 'react'
import { call, type Service, useAction } from './api'
import { Button, Icon, Out } from './ui'

const shortNote: Record<string, string> = {
  groq: 'Free, fast, no card needed', gemini: 'Free with a Google account', openrouter: 'Many models, some free',
  ollama: 'Runs on this computer, no key', custom: 'Any OpenAI-compatible service',
}

export function ServiceForm({ services, onDone, start = 'groq', done = 'Test and continue' }: {
  services: Service[]
  onDone: (name: string) => void
  start?: string
  done?: string
}) {
  const [id, setId] = useState(services.some((s) => s.id === start) ? start : 'groq')
  const [key, setKey] = useState('')
  const [base, setBase] = useState('')
  const [model, setModel] = useState('')
  const [shown, setShown] = useState(false)
  const act = useAction()
  const s = services.find((x) => x.id === id)
  if (!s) return null
  const pick = (next: string) => {
    setId(next)
    setKey('')
    setModel('')
    act.clear()
  }
  const send = (e: FormEvent) => {
    e.preventDefault()
    void act.run(async () => {
      const got = await call<{ name: string }>('settings/ai', { id, key, base_url: base, model })
      onDone(got.name)
    })
  }
  return (
    <form className="stack" style={{ gap: 18 }} onSubmit={send}>
      <div role="radiogroup" aria-label="AI service" className="stack" style={{ gap: 4 }}>
        {services.map((x) => (
          <button key={x.id} type="button" role="radio" aria-checked={x.id === id} className="service" onClick={() => pick(x.id)}>
            <i aria-hidden="true" />
            <span className="stack grow"><strong style={{ fontSize: 15 }}>{x.id === 'custom' ? 'Other' : x.name}</strong><span className="small muted">{shortNote[x.id] ?? x.note}</span></span>
            {x.id === 'groq' && <span className="small t-accent" style={{ fontWeight: 600 }}>Easiest</span>}
          </button>
        ))}
      </div>
      {s.key_url && s.needs_key && (
        <ol className="stack" style={{ gap: 12 }}>
          <li className="row wrap"><span className="num">1</span>Sign in to {s.name}<Out href={s.key_url}>Open the key page<Icon name="out" /></Out></li>
          <li className="row"><span className="num">2</span>Choose “Create API key” and copy it</li>
          <li className="row"><span className="num">3</span>Paste it here</li>
        </ol>
      )}
      {id === 'ollama' && <p className="small muted">Install <Out className="" href={s.key_url}>Ollama</Out>, then run: ollama pull {model || s.model}. It is slower and less exact than the others.</p>}
      {id === 'custom' && <label className="field"><span>Web address</span><input className="input" value={base} onChange={(e) => setBase(e.target.value)} placeholder="https://example.com/v1" inputMode="url" autoComplete="off" /></label>}
      {(id === 'custom' || id === 'ollama') && <label className="field"><span>Model</span><input className="input" value={model} onChange={(e) => setModel(e.target.value)} placeholder={s.model || 'Model name'} autoComplete="off" /></label>}
      <div className="row wrap" style={{ alignItems: 'flex-end' }}>
        {s.needs_key && (
          <label className="field grow" style={{ flexBasis: 240 }}><span>{id === 'custom' ? 'Your key' : `Your ${s.name} key`}</span>
            <span style={{ position: 'relative', display: 'block' }}>
              <input className="input" style={{ paddingRight: 54 }} type={shown ? 'text' : 'password'} value={key} onChange={(e) => setKey(e.target.value)}
                placeholder="Paste your key" autoComplete="off" spellCheck={false} aria-invalid={!!act.error} />
              <button type="button" className="btn bare square" style={{ position: 'absolute', right: 4, top: 4 }} aria-label={shown ? 'Hide the key' : 'Show the key'} onClick={() => setShown(!shown)}><Icon name="eye" /></button>
            </span>
          </label>
        )}
        <Button type="submit" look="strong" big busy={act.busy}>{act.busy ? 'Testing' : done}</Button>
      </div>
      {act.error && <p className="wrong" role="alert">{act.error.message}</p>}
      <p className="small muted row"><span className="t-good"><Icon name="lock" /></span>Your key stays in a private file next to your data.</p>
    </form>
  )
}
