import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Chain, Person } from '../types'
import { Garment, widthOf } from './Garment'
import { drawWool, Scene, type Peg, type Span, type Spot } from './scene'

type Props = {
  chain: Chain | null
  people: Person[]
  you?: string
  chosen?: string
  onChoose?: (id: string) => void
  canDrop?: string[]
  onDrop?: (id: string) => void
  label: string
}

const NARROW = 720
const WIDE = 1100
const ROW = 138

function places(ids: string[], width: number): Map<string, Spot> {
  if (width < NARROW) {
    // On a phone the line crosses from side to side, like one strung across a lane.
    return new Map(ids.map((id, i) => [id, { x: i % 2 ? width - 46 : 46, y: 74 + i * ROW }]))
  }
  // Labels are centred on their pegs, so the outer ones need room to stay inside the page margins.
  const edge = Math.min(72, width * 0.05) + 62
  const gap = ids.length > 1 ? (width - edge * 2) / (ids.length - 1) : 0
  return new Map(ids.map((id, i) => [id, { x: edge + gap * i, y: 92 + (i % 2) * 14 }]))
}

export function statusOf(chain: Chain, id: string): string {
  const index = chain.links.findIndex((l) => l.to === id)
  const gives = chain.links.find((l) => l.from === id)
  if (index >= 0 && chain.links[index].state === 'done') return 'Warm now'
  if (index < 0 && gives?.state === 'done') return 'Passed it on'
  const mine = chain.links.filter((l) => (l.from === id || l.to === id) && l.state !== 'done')
  return mine.every((l) => l.yes.includes(id)) ? 'Said yes' : 'Asked'
}

export function WoolLine({ chain, people, you, chosen, onChoose, canDrop = [], onDrop, label }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [scene] = useState(() => new Scene())
  const items = useRef(new Map<string, HTMLDivElement>())
  const labels = useRef(new Map<string, HTMLDivElement>())
  const [width, setWidth] = useState(0)
  const [drawn, setDrawn] = useState<{ spans: Span[]; pegs: Peg[] }>({ spans: [], pegs: [] })
  const still = useRef(false)

  const ids = chain?.people ?? []
  const narrow = width > 0 && width < NARROW
  const height = narrow ? Math.max(1, ids.length - 1) * ROW + 150 : width >= WIDE ? 315 : 280

  useLayoutEffect(() => {
    const watch = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)))
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])

  const firstWidth = useRef(0)
  useEffect(() => {
    if (!width) return
    still.current = matchMedia('(prefers-reduced-motion: reduce)').matches
    const resized = firstWidth.current !== width
    const started = firstWidth.current !== 0
    firstWidth.current = width
    scene.show(chain, places(ids, width), still.current || (resized && started))
    const refresh = () => setDrawn({ spans: [...scene.spans], pegs: [...scene.pegs.values()] })
    refresh()
    const later = setTimeout(() => {
      for (const [id, peg] of scene.pegs) if (peg.gone) scene.pegs.delete(id)
      refresh()
    }, 1750)
    return () => clearTimeout(later)
    // The chain object is new on every poll; its content is what matters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(chain), width, scene])

  useEffect(() => {
    if (!width) return
    const ctx = canvas.current!.getContext('2d')!
    const sharp = Math.min(devicePixelRatio || 1, 2)
    canvas.current!.width = width * sharp
    canvas.current!.height = height * sharp
    ctx.scale(sharp, sharp)
    const style = getComputedStyle(box.current!)
    const colours = {
      wool: style.getPropertyValue('--madder').trim(),
      dark: style.getPropertyValue('--madder-deep').trim(),
      light: style.getPropertyValue('--madder-light').trim(),
    }
    let frame = 0
    let before = performance.now()
    let visible = true
    const seen = new IntersectionObserver(([entry]) => (visible = entry.isIntersecting))
    seen.observe(box.current!)

    const tick = (now: number) => {
      frame = requestAnimationFrame(tick)
      const passed = Math.min(now - before, 48)
      before = now
      if (!visible) return
      if (!still.current) {
        const breeze = Math.sin(now / 1900) * 60 + Math.sin(now / 730) * 26
        scene.step(passed / 2, breeze)
        scene.step(passed / 2, breeze)
      }
      ctx.clearRect(0, 0, width, height)
      for (const span of scene.spans) drawWool(ctx, span, colours)
      for (const span of scene.spans) {
        const element = items.current.get(span.key)
        if (!element) continue
        const { x, y, lean, seen } = scene.hang(span)
        const w = widthOf(span.link.size, width >= WIDE)
        element.style.transform = `translate(${x - w / 2}px, ${y - w * 0.07}px) rotate(${lean}deg) scale(${0.6 + 0.4 * seen})`
        element.style.opacity = String(seen)
      }
      for (const peg of scene.pegs.values()) {
        const element = labels.current.get(peg.id)
        if (element) element.style.transform = `translate(${peg.at.x}px, ${peg.at.y}px)`
      }
    }
    frame = requestAnimationFrame(tick)
    return () => {
      cancelAnimationFrame(frame)
      seen.disconnect()
    }
  }, [width, height, scene])

  const person = (id: string) => people.find((p) => p.id === id)
  const hold = (map: Map<string, HTMLDivElement>, key: string) => (element: HTMLDivElement | null) => {
    if (element) map.set(key, element)
    else map.delete(key)
  }

  return (
    <div className="line" ref={box} style={{ height }} role="group" aria-label={label}>
      <canvas ref={canvas} style={{ width, height }} aria-hidden="true" />
      {drawn.spans.map((span) => (
        <div key={span.key} className="line-item" ref={hold(items.current, span.key)}>
          <Garment kind={span.link.kind} size={span.link.size} owner={span.link.from} big={width >= WIDE} />
        </div>
      ))}
      {drawn.pegs.map((peg) => {
        const p = person(peg.id)
        if (!p) return null
        const status = chain && !peg.gone ? statusOf(chain, peg.id) : 'Dropped out'
        const side = narrow ? (ids.indexOf(peg.id) % 2 ? 'right' : 'left') : 'centre'
        return (
          <div key={peg.id} className={`peg ${side} ${peg.gone ? 'gone' : ''}`} ref={hold(labels.current, peg.id)}>
            <span className={`pin ${p.outside ? 'outside' : ''} ${status === 'Warm now' || status === 'Passed it on' ? 'warm' : ''}`} />
            <div className="tag">
              {onChoose && !peg.gone ? (
                <button className="who" aria-pressed={chosen === p.id} onClick={() => onChoose(p.id)}>
                  {p.id === you ? `${p.name} (you)` : p.name}
                </button>
              ) : (
                <strong className="who">{p.name}</strong>
              )}
              <small>{p.outside ? p.area : status}</small>
              {p.outside && status === 'Warm now' && <small className="good">Warm now</small>}
              {onDrop && canDrop.includes(p.id) && !peg.gone && (
                <button className="drop" onClick={() => onDrop(p.id)}>
                  Drops out
                </button>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
