// Small text helpers, kept apart so they can be tested.

export const lakh = (n: number) => `₹${Number.isInteger(n) ? n : n.toFixed(1)} lakh`

export const payText = (n: number | null) => (n ? lakh(n) : 'Not stated')

export function yearsText(n: number) {
  if (n <= 0) return 'Fresher'
  if (n >= 15) return '15+ years'
  return n === 1 ? '1 year' : `${n} years`
}

export const plural = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`

export function listText(items: string[]) {
  if (items.length < 2) return items[0] ?? ''
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`
}

export const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('')

/** The end of a pay scale: round, and with room above what they hope for. */
export const scaleTop = (target: number, pays: (number | null)[] = []) => {
  const most = Math.max(target * 1.5, 12, ...pays.map((p) => (p ?? 0) * 1.08))
  return Math.min(Math.ceil(most / 5) * 5, 200)
}

/** "today, 08:30" or "tomorrow, 08:30" for the daily search. */
export function nextDaily(time: string, now = new Date()) {
  const [h, m] = time.split(':').map(Number)
  const later = h * 60 + m > now.getHours() * 60 + now.getMinutes()
  return `${later ? 'today' : 'tomorrow'}, ${time}`
}

const tidy: Record<string, string> = {
  sql: 'SQL', 'power bi': 'Power BI', aws: 'AWS', gcp: 'GCP', k8s: 'Kubernetes', seo: 'SEO',
  html: 'HTML', css: 'CSS', php: 'PHP', gst: 'GST', sap: 'SAP', crm: 'CRM', api: 'API',
  'ci/cd': 'CI/CD', 'node.js': 'Node.js', javascript: 'JavaScript', typescript: 'TypeScript',
  fastapi: 'FastAPI', nlp: 'NLP', ios: 'iOS', graphql: 'GraphQL', github: 'GitHub', jquery: 'jQuery',
  postgresql: 'PostgreSQL', mysql: 'MySQL', mongodb: 'MongoDB', dbt: 'dbt', '.net': '.NET',
}
const shortNames = ['go', 'git', 'vue', 'c++', 'nlp', 'elm', 'ios', 'r', 'c', 'c#']
/** "sns" is SNS, but "go" is Go. */
export const skillText = (s: string) =>
  tidy[s] ?? (s.length <= 3 && !shortNames.includes(s) ? s.toUpperCase() : s.charAt(0).toUpperCase() + s.slice(1))

export const whatsapp = (title: string, company: string, url: string) =>
  'https://wa.me/?text=' +
  encodeURIComponent(
    `${title} at ${company}\n${url}\nFound with cv-flow: https://github.com/satwikbasu/cv-flow`,
  )
