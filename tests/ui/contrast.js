() => {
  const canvas = document.createElement('canvas'); canvas.width = canvas.height = 1
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const rgba = (c) => { ctx.clearRect(0,0,1,1); ctx.fillStyle = c; ctx.fillRect(0,0,1,1)
    const d = ctx.getImageData(0,0,1,1).data; return [d[0], d[1], d[2], d[3] / 255] }
  const over = (a, b) => [0,1,2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1)
  const light = (c) => { const [r,g,b] = c.map((v) => { v /= 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }); return 0.2126*r + 0.7152*g + 0.0722*b }
  const ground = rgba(getComputedStyle(document.documentElement).getPropertyValue('--ground'))
  const out = []
  for (const e of document.querySelectorAll('#main *, header *')) {
    const text = [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data.trim()).join('')
    if (!text || !e.offsetParent || e.closest('[aria-hidden=true], .sr, .sheet, :disabled, .fade, .tabs [aria-current]')) continue
    const s = getComputedStyle(e), chain = []
    let seen = 1
    for (let p = e; p; p = p.parentElement) { chain.push(rgba(getComputedStyle(p).backgroundColor)); seen *= +getComputedStyle(p).opacity }
    if (seen < 0.99) continue
    const back = chain.reverse().reduce((b, c) => over(c, b), ground)
    const front = over(rgba(s.color), back)
    const [a, b] = [light(front.slice(0,3)), light(back.slice(0,3))].sort((x, y) => y - x)
    const ratio = (a + 0.05) / (b + 0.05), size = parseFloat(s.fontSize)
    const big = size >= 24 || (size >= 18.6 && +s.fontWeight >= 700)
    if (ratio < (big ? 3 : 4.5)) out.push(`${text.slice(0, 30)} ${ratio.toFixed(2)}`)
  }
  return out }
