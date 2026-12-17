import type { Chain, ChainLink } from '../types'

/** A washing line made of one strand of wool: a Verlet rope between pegs. */

export type Spot = { x: number; y: number }
type Point = { x: number; y: number; px: number; py: number }

const SEGMENTS = 16
const GRAVITY = 1500
const FALL = 1700 // ms before a broken piece is gone
const WHERE = { asked: 0.3, agreed: 0.36, meeting: 0.5, done: 0.7 }

export class Span {
  key: string
  link: ChainLink
  points: Point[] = []
  grow: number
  wait: number
  t: number
  brokenFor = -1

  constructor(key: string, link: ChainLink, from: Spot, grown: boolean, wait: number) {
    this.key = key
    this.link = link
    this.grow = grown ? 1 : 0
    this.wait = wait
    this.t = WHERE[link.state]
    for (let i = 0; i <= SEGMENTS; i++) this.points.push({ x: from.x, y: from.y, px: from.x, py: from.y })
  }
}

export type Peg = { id: string; at: Spot; to: Spot; gone: boolean }

const ease = (t: number) => 1 - (1 - t) ** 3

export class Scene {
  spans: Span[] = []
  pegs = new Map<string, Peg>()
  private made = 0

  /** Moves the line to a new chain. Pieces that no longer belong snap and fall. */
  show(chain: Chain | null, places: Map<string, Spot>, settled: boolean) {
    const links = chain?.links ?? []
    const key = (l: ChainLink) => `${l.from}>${l.to}`
    const wanted = new Map(links.map((l) => [key(l), l]))
    let snapped = false

    for (const span of this.spans) {
      const link = wanted.get(key(span.link))
      if (span.brokenFor >= 0) continue
      if (link) {
        span.link = link
        wanted.delete(key(link))
      } else {
        span.brokenFor = 0
        snapped = true
      }
    }
    for (const [id, at] of places) {
      const peg = this.pegs.get(id)
      if (peg && !peg.gone) peg.to = at
      else this.pegs.set(id, { id, at: { ...at }, to: at, gone: false })
    }
    for (const [id, peg] of this.pegs) if (!places.has(id)) peg.gone = true

    let order = 0
    for (const link of wanted.values()) {
      const from = this.pegs.get(link.from)!.at
      this.spans.push(new Span(`${key(link)}#${this.made++}`, link, from, settled, (snapped ? 900 : 100) + 380 * order++))
    }
    if (settled) {
      this.spans = this.spans.filter((s) => s.brokenFor < 0)
      for (const [id, peg] of this.pegs) {
        if (peg.gone) this.pegs.delete(id)
        else peg.at = { ...peg.to }
      }
      for (const span of this.spans) {
        span.t = WHERE[span.link.state]
        const [a, b] = this.ends(span)
        span.points.forEach((p, i) => {
          p.x = p.px = a.x + ((b.x - a.x) * i) / SEGMENTS
          p.y = p.py = a.y + ((b.y - a.y) * i) / SEGMENTS
        })
      }
      for (let i = 0; i < 260; i++) this.step(16, 0)
    }
  }

  private ends(span: Span): [Spot, Spot] {
    const a = this.pegs.get(span.link.from)!.at
    const b = this.pegs.get(span.link.to)!.at
    const g = ease(span.grow)
    return [a, { x: a.x + (b.x - a.x) * g, y: a.y + (b.y - a.y) * g - Math.sin(Math.PI * g) * 46 }]
  }

  step(ms: number, breeze: number) {
    const dt = Math.min(ms, 24) / 1000
    for (const peg of this.pegs.values()) {
      if (peg.gone) continue
      const k = 1 - Math.exp(-5 * dt)
      peg.at.x += (peg.to.x - peg.at.x) * k
      peg.at.y += (peg.to.y - peg.at.y) * k
    }
    for (const span of this.spans) {
      if (span.brokenFor >= 0) span.brokenFor += ms
      else if (span.wait > 0) span.wait -= ms
      else if (span.grow < 1) span.grow = Math.min(1, span.grow + ms / 620)
      span.t += (WHERE[span.link.state] - span.t) * (1 - Math.exp(-2.2 * dt))
      this.swing(span, dt, breeze)
    }
    this.spans = this.spans.filter((s) => s.brokenFor < FALL)
  }

  private swing(span: Span, dt: number, breeze: number) {
    const points = span.points
    const broken = span.brokenFor >= 0
    const holder = this.pegs.get(span.link.from)
    const held = !broken || (holder !== undefined && !holder.gone)
    const load = Math.round(span.t * SEGMENTS)

    points.forEach((p, i) => {
      const vx = (p.x - p.px) * 0.985
      const vy = (p.y - p.py) * 0.985
      p.px = p.x
      p.py = p.y
      p.x += vx + breeze * dt * dt * (i === load ? 1.6 : 1)
      p.y += vy + GRAVITY * (i === load ? 2.4 : 1) * dt * dt
    })

    const last = points[SEGMENTS]
    const [a, b] = broken ? [holder?.at ?? points[0], last] : this.ends(span)
    const across = broken
      ? (span.points as Point[] & { rest?: number }).rest ?? 14
      : (Math.hypot(b.x - a.x, b.y - a.y) * 1.07) / SEGMENTS
    if (!broken) (span.points as Point[] & { rest?: number }).rest = across

    for (let round = 0; round < 14; round++) {
      if (held) Object.assign(points[0], { x: a.x, y: a.y })
      if (!broken) Object.assign(last, { x: b.x, y: b.y })
      for (let i = 0; i < SEGMENTS; i++) {
        const p = points[i]
        const q = points[i + 1]
        const dx = q.x - p.x
        const dy = q.y - p.y
        const far = Math.hypot(dx, dy) || 0.001
        if (far <= across) continue
        const pull = (far - across) / far / 2
        p.x += dx * pull
        p.y += dy * pull
        q.x -= dx * pull
        q.y -= dy * pull
      }
    }
    if (held) Object.assign(points[0], { x: a.x, y: a.y })
    if (!broken) Object.assign(last, { x: b.x, y: b.y })
  }

  /** Where the garment hangs, and how far it leans. */
  hang(span: Span): Spot & { lean: number; seen: number } {
    const at = span.t * SEGMENTS
    const i = Math.min(Math.floor(at), SEGMENTS - 1)
    const [p, q] = [span.points[i], span.points[i + 1]]
    const part = at - i
    const seen = span.brokenFor >= 0 ? Math.max(0, 1 - (span.brokenFor / 1500) ** 2) : Math.max(0, (span.grow - 0.4) / 0.6)
    const lean = Math.max(-16, Math.min(16, (p.x - p.px) * 2.4 + Math.atan2(q.y - p.y, q.x - p.x) * 8))
    return { x: p.x + (q.x - p.x) * part, y: p.y + (q.y - p.y) * part, lean, seen }
  }
}

/** Draws wool: a dark edge, the strand, and short slanted fibres that make it look twisted. */
export function drawWool(ctx: CanvasRenderingContext2D, span: Span, colours: { wool: string; dark: string; light: string }) {
  const points = span.points
  if (span.grow === 0 && span.brokenFor < 0) return
  const agreed = span.link.state !== 'asked'
  const width = agreed ? 7 : 4
  ctx.globalAlpha = span.brokenFor >= 0 ? Math.max(0, 1 - span.brokenFor / FALL) : 1
  ctx.lineCap = ctx.lineJoin = 'round'

  const path = new Path2D()
  path.moveTo(points[0].x, points[0].y)
  for (let i = 1; i < points.length - 1; i++) {
    path.quadraticCurveTo(points[i].x, points[i].y, (points[i].x + points[i + 1].x) / 2, (points[i].y + points[i + 1].y) / 2)
  }
  path.lineTo(points.at(-1)!.x, points.at(-1)!.y)

  ctx.strokeStyle = colours.dark
  ctx.lineWidth = width + 2.5
  ctx.stroke(path)
  ctx.strokeStyle = colours.wool
  ctx.lineWidth = width
  ctx.stroke(path)

  ctx.strokeStyle = colours.light
  ctx.lineWidth = 1.3
  ctx.beginPath()
  let left = 0
  const gap = 5.5
  for (let i = 0; i < points.length - 1; i++) {
    const [p, q] = [points[i], points[i + 1]]
    const long = Math.hypot(q.x - p.x, q.y - p.y)
    if (long < 0.5) continue
    const [ux, uy] = [(q.x - p.x) / long, (q.y - p.y) / long]
    let at = left
    for (; at < long; at += gap) {
      const [x, y, r] = [p.x + ux * at, p.y + uy * at, width * 0.42]
      ctx.moveTo(x - ux * 2 - uy * r, y - uy * 2 + ux * r)
      ctx.lineTo(x + ux * 2 + uy * r, y + uy * 2 - ux * r)
    }
    left = at - long
  }
  ctx.stroke()

  if (span.brokenFor >= 0) {
    // A frayed end where it snapped.
    const [p, q] = [points.at(-2)!, points.at(-1)!]
    const angle = Math.atan2(q.y - p.y, q.x - p.x)
    ctx.strokeStyle = colours.wool
    ctx.lineWidth = 1.4
    ctx.beginPath()
    for (const spread of [-0.7, -0.35, 0, 0.35, 0.7]) {
      ctx.moveTo(q.x, q.y)
      ctx.lineTo(q.x + Math.cos(angle + spread) * 12, q.y + Math.sin(angle + spread) * 12)
    }
    ctx.stroke()
  }
  ctx.globalAlpha = 1
}
