// What to look for: job titles, places on the map, years and pay. Used in setup and in settings.
import { AnimatePresence, motion } from 'motion/react'
import { type CSSProperties, useId, useState } from 'react'
import type { Look } from './api'
import { Icon, soft, Toggle } from './ui'
import { lakh, yearsText } from './words'

const W = 360
const H = 400
const point = (lon: number, lat: number) => [10 + ((lon - 68) / 29) * W, 10 + ((37 - lat) / 29) * H]
const border: [number, number][] = [[74.5, 37], [77.8, 35.5], [79, 34], [78.8, 32.5], [81, 30.2], [84, 28.5], [88.2, 27.4], [88.6, 28], [89.8, 26.8], [92, 27.6], [95, 29.2], [97, 28.2], [96, 27], [95, 26], [94.5, 24.5], [93.4, 23.8], [92.6, 22], [92, 23.6], [91.8, 24.2], [90, 25.2], [89, 25.6], [88.5, 24.5], [88.8, 22.2], [87, 21.5], [86, 20], [84.5, 18.5], [82.3, 16.5], [80.3, 15.5], [80.2, 13], [79.8, 10.3], [78.2, 8.1], [77, 8.3], [76.3, 9.8], [75.5, 12], [74.6, 14], [73.5, 16], [72.9, 19], [72.8, 20.8], [72.6, 21.4], [70, 20.8], [69, 22.5], [68.4, 23.5], [69.5, 24.3], [71, 24.6], [70, 26.5], [71, 27.9], [73, 29.8], [74.5, 31], [74.5, 32.5], [74, 34], [73.5, 35.5]]
const land = border.map((p, i) => (i ? 'L' : 'M') + point(...p).map((v) => v.toFixed(1)).join(' ')).join(' ') + 'Z'
const cities: [name: string, lon: number, lat: number, side: 'start' | 'end'][] = [
  ['Delhi NCR', 77.2, 28.6, 'end'], ['Jaipur', 75.79, 26.91, 'end'], ['Ahmedabad', 72.57, 23.02, 'start'],
  ['Mumbai', 72.88, 19.08, 'end'], ['Pune', 73.86, 18.52, 'start'], ['Hyderabad', 78.47, 17.38, 'start'],
  ['Bengaluru', 77.6, 12.97, 'end'], ['Chennai', 80.27, 13.08, 'start'], ['Kochi', 76.27, 9.93, 'end'],
  ['Kolkata', 88.36, 22.57, 'end'],
]
export const cityNames = cities.map(([name]) => name)

const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()
const without = (list: string[], item: string) => list.filter((x) => !same(x, item))
const added = (list: string[], item: string) => {
  const clean = item.trim().replace(/\s+/g, ' ')
  return clean && !list.some((x) => same(x, clean)) ? [...list, clean] : list
}

/** A list of words with a box to add more. What is typed counts even without pressing Enter. */
export function Words({ label, list, onChange, ideas = [], hint, hideLabel }: {
  label: string
  list: string[]
  onChange: (list: string[]) => void
  ideas?: string[]
  hint: string
  hideLabel?: boolean
}) {
  const [draft, setDraft] = useState('')
  const id = useId()
  const add = (text: string) => {
    onChange(text.split(',').reduce(added, list))
    setDraft('')
  }
  const more = ideas.filter((i) => !list.some((x) => same(x, i)))
  return (
    <div className="field" style={{ gap: 10 }}>
      <label htmlFor={id} className={hideLabel ? 'sr' : ''}>{label}</label>
      <div className="box">
        <AnimatePresence mode="popLayout">
          {list.map((x) => (
            <motion.span key={x} layout className="chip x" initial={{ scale: 0.8, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.8, opacity: 0 }} transition={soft}>{x}
              <button type="button" aria-label={`Remove ${x}`} onClick={() => onChange(without(list, x))}><Icon name="x" size={12} /></button>
            </motion.span>
          ))}
        </AnimatePresence>
        <input id={id} value={draft} placeholder={list.length ? 'Add another' : hint} onChange={(e) => setDraft(e.target.value)}
          autoComplete="off" onBlur={() => draft.trim() && add(draft)}
          onKeyDown={(e) => {
            if ((e.key === 'Enter' || e.key === ',') && draft.trim()) {
              e.preventDefault()
              add(draft)
            } else if (e.key === 'Backspace' && !draft && list.length) onChange(list.slice(0, -1))
          }} />
      </div>
      {more.length > 0 && (
        <div className="options" aria-label="Ideas">
          {more.slice(0, 6).map((x) => <button key={x} type="button" className="chip" onClick={() => add(x)}><Icon name="plus" size={12} />{x}</button>)}
        </div>
      )}
    </div>
  )
}

export function Places({ list, onChange }: { list: string[]; onChange: (list: string[]) => void }) {
  const on = (name: string) => list.some((x) => same(x, name))
  const flip = (name: string) => onChange(on(name) ? without(list, name) : [...list, name])
  const others = list.filter((x) => !cityNames.some((c) => same(c, x)) && !same(x, 'Remote') && !same(x, 'India'))
  return (
    <div className="mapwrap">
      <svg className="map" viewBox="0 0 380 420" aria-hidden="true">
        <path className="land" d={land} />
        {cities.map(([name, lon, lat, side]) => {
          const [x, y] = point(lon, lat)
          return (
            <g key={name}>
              <circle cx={x} cy={y} r="17" fill="transparent" stroke="none" style={{ fill: 'transparent', stroke: 'none' }} onClick={() => flip(name)} />
              <circle className={on(name) ? 'on' : ''} cx={x} cy={y} r={on(name) ? 10 : 6} onClick={() => flip(name)} />
              {on(name) && <text x={side === 'end' ? x - 15 : x + 15} y={y + 5} textAnchor={side}>{name}</text>}
            </g>
          )
        })}
      </svg>
      <div className="stack" style={{ gap: 14 }}>
        <div>
          <Toggle on={on('Remote')} onChange={() => flip('Remote')}>Remote</Toggle>
          <Toggle on={on('India')} onChange={() => flip('India')}>Anywhere in India</Toggle>
        </div>
        <div className="options" role="group" aria-label="Cities">
          {cityNames.map((c) => <button key={c} type="button" className="chip" aria-pressed={on(c)} onClick={() => flip(c)}>{c}</button>)}
        </div>
        <Words label="Another place" hint="Another city" list={others} hideLabel
          onChange={(next) => onChange([...list.filter((x) => !others.includes(x)), ...next])} />
      </div>
    </div>
  )
}

const fill = (at: number, max: number) => ({ '--at': `${(at / max) * 100}%` }) as CSSProperties

export function Years({ years, onChange }: { years: number | null; onChange: (n: number) => void }) {
  const id = useId()
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row between"><label htmlFor={id} style={{ fontWeight: 600, fontSize: 14 }}>Years of experience</label>
        <strong className="display" style={{ fontSize: 24 }}>{years === null ? 'Slide to set' : yearsText(years)}</strong></div>
      <input id={id} type="range" min="0" max="15" value={Math.min(years ?? 0, 15)} style={fill(Math.min(years ?? 0, 15), 15)}
        aria-valuetext={years === null ? 'Not set' : yearsText(years)} onChange={(e) => onChange(Number(e.target.value))}
        onPointerUp={(e) => years === null && onChange(Number(e.currentTarget.value))} />
      <div className="row between small muted" aria-hidden="true"><span>Fresher</span><span>5</span><span>10</span><span>15+</span></div>
    </div>
  )
}

const mood = (n: number) => (n === 0 ? 'show me everything' : n < 5 ? 'a first step' : n < 12 ? 'fair' : n < 25 ? 'good going' : 'aiming high')

export function PayRange({ min, target, onChange }: { min: number; target: number; onChange: (min: number, target: number) => void }) {
  const ids = [useId(), useId()]
  const most = Math.max(50, target, min)
  return (
    <div className="stack" style={{ gap: 14 }}>
      <div className="stack">
        <div className="row between"><label htmlFor={ids[0]} style={{ fontWeight: 600, fontSize: 14 }}>The least you would take</label>
          <span className="row"><span className="small t-good">{mood(min)}</span><strong className="display" style={{ fontSize: 24 }}>{min ? lakh(min) : 'Any pay'}</strong></span></div>
        <input id={ids[0]} type="range" min="0" max={most} value={min} style={fill(min, most)} aria-valuetext={min ? lakh(min) : 'Any pay'}
          onChange={(e) => onChange(Number(e.target.value), Math.max(target, Number(e.target.value)))} />
      </div>
      <div className="stack">
        <div className="row between"><label htmlFor={ids[1]} style={{ fontWeight: 600, fontSize: 14 }}>What you hope for</label>
          <strong className="display t-accent" style={{ fontSize: 24 }}>{target ? lakh(target) : 'Not set'}</strong></div>
        <input id={ids[1]} type="range" min="0" max={most} value={target} style={fill(target, most)} aria-valuetext={target ? lakh(target) : 'Not set'}
          onChange={(e) => onChange(Math.min(min, Number(e.target.value)), Number(e.target.value))} />
      </div>
      <p className="small muted">Per year. Posts that state less than your least are taken out. Posts with no pay stay in.</p>
    </div>
  )
}

export function LookForm({ look, onChange, ideas, errors = {} }: {
  look: Look
  onChange: (look: Look) => void
  ideas?: string[]
  errors?: Record<string, string>
}) {
  const wrong = (k: string) => errors[k] && <p className="wrong" role="alert">{errors[k]}</p>
  return (
    <div className="stack" style={{ gap: 26 }}>
      <div><Words label="Jobs you want" hint="For example, data analyst" list={look.terms} ideas={ideas} onChange={(terms) => onChange({ ...look, terms })} />{wrong('terms')}</div>
      <div className="stack" style={{ gap: 10 }}><span style={{ fontWeight: 600, fontSize: 14 }}>Where you would work</span>
        <Places list={look.places} onChange={(places) => onChange({ ...look, places })} />{wrong('locations')}</div>
      <Years years={look.years} onChange={(years) => onChange({ ...look, years })} />{wrong('years')}
      <PayRange min={look.min_pay} target={look.target_pay} onChange={(min_pay, target_pay) => onChange({ ...look, min_pay, target_pay })} />{wrong('target_pay')}
    </div>
  )
}
