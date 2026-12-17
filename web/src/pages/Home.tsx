import { useEffect, useState } from 'react'
import { Link } from 'wouter'
import { WoolLine } from '../line/WoolLine'
import { BOT, BOT_NAME } from '../links'
import { STORY, STORY_PEOPLE } from '../story'

const CHAT: [from: 'you' | 'silsila', lang: string, text: string][] = [
  ['you', 'hi', 'मेरे पास एक कंबल है, किसी को दे सकता हूँ'],
  ['silsila', 'hi', 'कंबल लिख लिया। जिसके काम आएगा, मिलते ही बताऊँगी।'],
  ['you', 'hi-Latn', 'Beti ka sweater chhota ho gaya, ab 12 saal ki hai'],
  ['silsila', 'hi-Latn', 'Aur purana wala kis size ka hai? Naya aane ke baad woh kisi aur ke kaam aayega.'],
]

export function Home() {
  const [scene, setScene] = useState(0)
  const [playing, setPlaying] = useState(() => !matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    if (!playing) return
    const next = setTimeout(() => setScene((n) => (n + 1) % STORY.length), STORY[scene].ms)
    return () => clearTimeout(next)
  }, [scene, playing])

  return (
    <main>
      <section className="hero">
        <h1>One spare jacket can warm a whole lane.</h1>
        <div className="intro">
          <p className="lead">
            A new jacket frees an old one. That fits the next person, whose old one fits somebody smaller. Silsila finds the
            chain, arranges every handover over chat, and finds another way when someone drops out.
          </p>
          <div className="actions">
            <a href={BOT} className="button main">Message the bot</a>
            <Link href="/try" className="button">Try it here</Link>
          </div>
        </div>
        <WoolLine chain={STORY[scene].chain} people={STORY_PEOPLE} label="An example chain of five people" />
        <div className="caption">
          <p>{STORY[scene].says}</p>
          <button className="plain" onClick={() => setPlaying(!playing)}>{playing ? 'Pause' : 'Play'}</button>
        </div>
      </section>

      <section className="paper two">
        <h2>You give yours away only after yours has arrived.</h2>
        <div>
          <p>
            That one rule holds the whole thing up. People change their minds, buses run late, sweaters turn out too small.
            When a chain breaks, whoever was waiting still has what they had. Nobody ends up colder for having said yes.
          </p>
          <p>
            A chain ends with someone who has nothing to pass on. If a person sleeping or working outside can be reached,
            the chain goes to them first. Anyone who walks past them can put them on the list.
          </p>
        </div>
      </section>

      <section className="paper two bot">
        <div>
          <h2>It lives in your chats.</h2>
          <p>
            Write to it on Telegram the way you talk, in Hindi, Hinglish, English, Marathi, Punjabi, Bengali or Gujarati.
            There is no app to install and no form to fill in.
          </p>
          <div className="scan">
            <img src="/bot-qr.svg" alt="QR code that opens the Silsila bot on Telegram" width="132" height="132" />
            <p>
              Scan this with your phone, or open <a href={BOT}>{BOT_NAME}</a>
            </p>
          </div>
        </div>
        <figure className="sample">
          <ol>
            {CHAT.map(([from, lang, text]) => (
              <li key={text} className={from === 'you' ? 'user' : 'assistant'} lang={lang}>{text}</li>
            ))}
          </ol>
          <figcaption>An example chat</figcaption>
        </figure>
      </section>

      <section className="paper two">
        <h2>Anywhere in India.</h2>
        <div>
          <p>
            Between 2019 and 2023, 3,639 people in India died of exposure to cold, according to{' '}
            <a href="https://morungexpress.com/3639-cold-wave-deaths-from-2019-2023-nhrc-directs-states-to-protect-homeless-infants">
              national crime records cited by the Human Rights Commission
            </a>
            .
          </p>
          <p>
            Share a location in any district and Silsila looks for neighbours there. Each district has its own chains, and
            every evening it checks its own weather. On a dangerously cold night it waits less before finding another way.
          </p>
        </div>
      </section>
    </main>
  )
}
