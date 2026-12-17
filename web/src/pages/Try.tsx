import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { WoolLine } from '../line/WoolLine'
import type { Person, Ruling, Town } from '../types'

const KEEP = 'silsila-evening'
const clock = (at: string) => new Date(at).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })

export function Try() {
  const [town, setTown] = useState<Town | null>(null)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [chosen, setChosen] = useState('riya')
  const working = useRef(false)

  const act = useCallback(async (what: () => Promise<Town>) => {
    if (working.current) return
    working.current = true
    setBusy(true)
    try {
      const next = await what()
      sessionStorage.setItem(KEEP, next.id)
      setTown(next)
      setProblem('')
    } catch (e) {
      setProblem((e as Error).message)
    } finally {
      working.current = false
      setBusy(false)
    }
  }, [])

  const begin = useCallback(
    (city?: string) => {
      setChosen('riya')
      return act(() => api.start(city))
    },
    [act],
  )

  useEffect(() => {
    const before = sessionStorage.getItem(KEEP)
    act(() => (before ? api.look(before).catch(() => api.start()) : api.start()))
  }, [act])

  // The neighbours answer one at a time, slowly enough to follow.
  useEffect(() => {
    if (!town?.busy || busy || problem) return
    const next = setTimeout(() => act(() => api.step(town.id)), 1500)
    return () => clearTimeout(next)
  }, [town, busy, problem, act])

  if (!town)
    return (
      <main className="try">
        <p className="loading" role="status">{problem || 'Hanging up the line…'}</p>
        {problem && <button className="button" onClick={() => begin()}>Try again</button>}
      </main>
    )

  const chain = town.chains.find((c) => c.people.includes(town.you)) ?? town.chains.at(-1) ?? null
  const person = town.people.find((p) => p.id === chosen) ?? town.people[0]
  const reach = town.people.find((p) => p.id === person.through) ?? person
  const others = town.people.filter((p) => !chain?.people.includes(p.id) && p.id !== town.you && (p.needs || p.gives))

  return (
    <main className="try">
      <div className="evening">
        <p>
          <strong>{clock(town.now)}</strong> among invented neighbours in{' '}
          <select aria-label="City" value={town.city} disabled={busy} onChange={(e) => begin(e.target.value)}>
            {Object.entries(town.cities).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          {town.cold ? ', on a dangerously cold night' : ''}
        </p>
        <div className="controls">
          <button className="button small" disabled={busy || !chain || chain.finished} onClick={() => act(() => api.wait(town.id, 60))}>
            Skip an hour
          </button>
          <button className="button small" disabled={busy || town.cold} onClick={() => act(() => api.cold(town.id))}>
            {town.cold ? 'Cold night is on' : 'Make it a cold night'}
          </button>
          <button className="button small" disabled={busy} onClick={() => begin(town.city)}>Start again</button>
        </div>
      </div>

      {chain ? (
        <WoolLine
          chain={chain}
          people={town.people}
          you={town.you}
          chosen={chosen}
          onChoose={setChosen}
          canDrop={town.can_drop}
          onDrop={(id) => act(() => api.drop(town.id, id))}
          label="The chain so far"
        />
      ) : (
        <div className="empty-line">
          <p>You are Riya's parent, and her sweater is too small. Tell Silsila, in any words you like.</p>
        </div>
      )}
      {problem && (
        <p className="problem" role="alert">
          {problem} <button className="plain" onClick={() => setProblem('')}>Carry on</button>
        </p>
      )}

      <div className="panels">
        <Chat
          key={reach.id}
          town={town}
          person={person}
          reach={reach}
          busy={busy}
          onBack={() => setChosen(town.you)}
          onSay={(text) => act(() => api.say(town.id, text))}
        />
        <Happened town={town} />
        <section className="panel">
          <h2>Also nearby</h2>
          {others.length ? (
            <ul className="people">{others.map((p) => <Neighbour key={p.id} p={p} />)}</ul>
          ) : (
            <p className="note">Everyone nearby is on the line.</p>
          )}
        </section>
      </div>
    </main>
  )
}

function Neighbour({ p }: { p: Person }) {
  const needs = p.needs && `needs size ${p.needs}`
  const gives = p.gives && `can pass on a size ${p.gives.size} ${p.gives.kind}`
  return (
    <li>
      <strong>{p.name}</strong> <span>{p.area}</span>
      <small>{[needs, gives].filter(Boolean).join(', ')}</small>
    </li>
  )
}

type ChatProps = {
  town: Town
  person: Person
  reach: Person
  busy: boolean
  onBack: () => void
  onSay: (text: string) => void
}

function Chat({ town, person, reach, busy, onBack, onSay }: ChatProps) {
  const mine = reach.id === town.you
  const lines = town.chats[reach.id] ?? []
  const [text, setText] = useState('')
  const [sending, setSending] = useState('')
  const list = useRef<HTMLOListElement>(null)

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight })
  }, [lines.length, sending])
  useEffect(() => {
    if (!busy) setSending('')
  }, [busy])

  const send = (words: string) => {
    const clean = words.trim()
    if (!clean || busy) return
    setSending(clean)
    setText('')
    onSay(clean)
  }

  return (
    <section className="panel chat">
      <header>
        <h2>{mine ? 'Your chat with Silsila' : `${reach.name}'s chat`}</h2>
        {!mine && <button className="plain" onClick={onBack}>Back to yours</button>}
      </header>
      {person.through && (
        <p className="note">{reach.name} saw this child and answers for them. Silsila never writes to the child.</p>
      )}
      <ol ref={list} aria-live="polite" tabIndex={0} aria-label="Messages">
        {!lines.length && !sending && <li className="note">{mine ? 'Pick a line below or write your own.' : 'Nothing yet.'}</li>}
        {lines.map((line, i) => (
          <li key={i} className={line.who}>
            <p>{line.text}</p>
            <small>{clock(line.at)}</small>
          </li>
        ))}
        {sending && (
          <>
            <li className="user">
              <p>{sending}</p>
              <small>Sending</small>
            </li>
            <li className="assistant">
              <p className="typing">
                <i /><i /><i />
                <span className="hidden">Silsila is writing</span>
              </p>
            </li>
          </>
        )}
      </ol>
      {mine && (
        <>
          <div className="replies">
            {town.replies.map((r) => (
              <button key={r} disabled={busy} onClick={() => send(r)}>{r}</button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              send(text)
            }}
          >
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={300} aria-label="Your message" placeholder="Hindi, Hinglish or English" />
            <button className="button main small" disabled={busy || !text.trim()}>Send</button>
          </form>
        </>
      )}
    </section>
  )
}

const BECAUSE: Record<string, string> = {
  stopped: 'they asked us to stop',
  receiverBusy: 'they are in another chain',
  receiverNeedsIt: 'it does not fit them',
  bothSaidYes: 'both have not said yes yet',
  toTheGiver: 'that is not the person bringing it',
  earlierHandoversDone: 'the handover before it is not done',
  isReceiver: 'they are not the one receiving it',
}
const BAD_WHEN_TRUE = new Set(['stopped', 'receiverBusy'])

function reason(r: Ruling): string {
  if (r.allowed) return 'Allowed'
  const why = Object.entries(r.because)
    .filter(([k, v]) => v === BAD_WHEN_TRUE.has(k))
    .map(([k]) => BECAUSE[k])
  return `Blocked: ${why.join(', and ') || 'only a person can do this'}`
}

function Happened({ town }: { town: Town }) {
  const [tab, setTab] = useState<'events' | 'rules'>('events')
  const events = [...town.events].reverse()
  // Routine messages would bury everything else, so they are only counted.
  const routine = (r: Ruling) => r.allowed && r.action === 'Send a message'
  const sent = town.rulings.filter(routine).length
  const rulings = town.rulings.filter((r) => !routine(r)).reverse()
  const blocked = rulings.filter((r) => !r.allowed).length
  return (
    <section className="panel happened">
      <div className="tabs">
        <button aria-pressed={tab === 'events'} onClick={() => setTab('events')}>What happened</button>
        <button aria-pressed={tab === 'rules'} onClick={() => setTab('rules')}>
          Rule checks{blocked ? ` (${blocked} blocked)` : ''}
        </button>
      </div>
      <ol tabIndex={0} aria-label={tab === 'events' ? 'What happened' : 'Rule checks'}>
        {tab === 'events' &&
          events.map((e, i) => (
            <li key={events.length - i} className={e.kind}>
              <time>{clock(e.at)}</time>
              <p>{e.kind === 'why' ? <>Why this way? <q>{e.text}</q></> : e.text}</p>
            </li>
          ))}
        {tab === 'rules' &&
          rulings.map((r, i) => (
            <li key={rulings.length - i} className={r.allowed ? 'allowed' : 'blocked'}>
              <p>
                {r.action}
                <small>{reason(r)}</small>
              </p>
            </li>
          ))}
        {tab === 'rules' && sent > 0 && <li className="note">Also checked and allowed: {sent} recent messages.</li>}
        {!(tab === 'events' ? events : rulings).length && <li className="note">Nothing yet.</li>}
      </ol>
    </section>
  )
}
