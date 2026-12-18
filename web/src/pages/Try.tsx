import { type CSSProperties, useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { WoolLine } from '../line/WoolLine'
import type { Person, Ruling, Step, Town } from '../types'

const KEEP = 'silsila-evening'
const clock = (at: string) => new Date(at).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })

export function Try() {
  const [town, setTown] = useState<Town | null>(null)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [chosen, setChosen] = useState('riya')
  const working = useRef(false)
  const [mending, setMending] = useState(false)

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
          onDrop={(id) => {
            setMending(true)
            act(() => api.drop(town.id, id)).finally(() => setMending(false))
          }}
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
        <Happened key={town.id} town={town} mending={mending} />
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
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={300} aria-label="Your message" placeholder="Write in your own words" />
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
  askedTwice: 'they were already asked twice',
  coldAndOutside: 'somebody is outside on a dangerously cold night',
}
const BAD_WHEN_TRUE = new Set(['stopped', 'receiverBusy', 'askedTwice', 'coldAndOutside'])

function reason(r: Ruling): string {
  if (r.allowed) return 'Allowed'
  const { coldNight, outsideWaiting, ...because } = r.because
  const why = Object.entries({ ...because, coldAndOutside: Boolean(coldNight && outsideWaiting) })
    .filter(([k, v]) => v === BAD_WHEN_TRUE.has(k))
    .map(([k]) => BECAUSE[k])
  return `Blocked: ${why.join(', and ') || 'only a person can do this'}`
}

// What each of the agent's tools is for, in plain words. The last six only run when a chain is in trouble.
const DID: Record<string, string> = {
  save_offer: 'Noted what you can give',
  save_need: 'Noted what you need',
  save_outgrown: 'Noted what you need and what you can pass on',
  ask_where_someone_is: 'Asked where the person outside is',
  agree: 'Took that as a yes',
  decline: 'Took that as a no',
  got_it: 'Took that as arrived',
  they_got_it: 'Took that as arrived for them',
  report_problem: 'Noted the problem',
  suggest_meeting: 'Passed on a time and a place',
  agree_meeting: 'Agreed the time and the place',
  my_chain: 'Looked up your chain',
  stop_messages: 'Removed your details',
  find_ways: 'Searched for ways to carry on',
  check_person: 'Looked at what someone did before',
  past_repairs: 'Looked at how earlier repairs turned out',
  check_tonight: 'Checked tonight',
  ask_again: 'Asked them once more',
  choose_repair: 'Decided',
}
const TRIED: Record<string, string> = {
  ask_again: 'Wanted to ask them once more',
  got_it: 'Tried to mark it as done',
  they_got_it: 'Tried to mark it as done for them',
}
const MENDS = new Set(Object.keys(DID).slice(-6))

/** Steps taken at the same moment belong to one piece of work. */
function inGroups(steps: Step[]): Step[][] {
  const groups: Step[][] = []
  for (const s of steps.filter((s) => s.tool in DID)) {
    const last = groups.at(-1)
    if (last && last[0].at === s.at) last.push(s)
    else groups.push([s])
  }
  return groups.reverse()
}

function Happened({ town, mending }: { town: Town; mending: boolean }) {
  const [tab, setTab] = useState<'events' | 'agent' | 'rules'>('events')
  const events = [...town.events].reverse()
  const groups = inGroups(town.steps)
  const mended = groups.filter((g) => g.some((s) => MENDS.has(s.tool))).length
  const before = useRef(mended)
  useEffect(() => {
    if (mending || mended > before.current) setTab('agent')
    before.current = mended
  }, [mending, mended])
  // Routine messages would bury everything else, so they are only counted.
  const routine = (r: Ruling) => r.allowed && r.action === 'Send a message'
  const sent = town.rulings.filter(routine).length
  const rulings = town.rulings.filter((r) => !routine(r)).reverse()
  const blocked = rulings.filter((r) => !r.allowed).length
  const why = (at: string) => town.events.findLast((e) => e.kind === 'why' && e.at === at)?.text
  const name = { events: 'What happened', agent: "Agent's steps", rules: 'Rule checks' }[tab]
  const empty = tab === 'events' ? !events.length : tab === 'agent' ? !groups.length && !mending : !rulings.length
  return (
    <section className="panel happened">
      <div className="tabs">
        <button aria-pressed={tab === 'events'} onClick={() => setTab('events')}>What happened</button>
        <button aria-pressed={tab === 'agent'} onClick={() => setTab('agent')}>Agent's steps</button>
        <button aria-pressed={tab === 'rules'} onClick={() => setTab('rules')}>
          Rules{blocked ? ` (${blocked} blocked)` : ''}
        </button>
      </div>
      <ol tabIndex={0} aria-label={name}>
        {tab === 'events' &&
          events.map((e, i) => (
            <li key={events.length - i} className={e.kind}>
              <time>{clock(e.at)}</time>
              <p>{e.kind === 'why' ? <>Why this way? <q>{e.text}</q></> : e.text}</p>
            </li>
          ))}
        {tab === 'agent' && mending && (
          <li className="working" role="status">Looking into it and deciding what to do…</li>
        )}
        {tab === 'agent' &&
          groups.map((steps) => {
            const mend = steps.some((s) => MENDS.has(s.tool))
            return (
              <li key={steps[0].at} className="group">
                <h3>
                  <time>{clock(steps[0].at)}</time> {mend ? 'The chain was in trouble' : 'Read your message'}
                </h3>
                <ol>
                  {steps.filter((s) => !mend || MENDS.has(s.tool)).map((s, i) => (
                    <li key={i} className={s.ok ? '' : 'blocked'} style={{ '--i': i } as CSSProperties}>
                      {s.ok ? DID[s.tool] : (TRIED[s.tool] ?? DID[s.tool])}
                      {(MENDS.has(s.tool) || !s.ok) && <small>{s.result}</small>}
                    </li>
                  ))}
                  {mend && why(steps[0].at) && (
                    <li className="because" style={{ '--i': steps.length } as CSSProperties}><q>{why(steps[0].at)}</q></li>
                  )}
                </ol>
              </li>
            )
          })}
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
        {empty && <li className="note">{tab === 'agent' ? 'The agent has not had to do anything yet.' : 'Nothing yet.'}</li>}
      </ol>
    </section>
  )
}
