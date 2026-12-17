import { Link } from 'wouter'

const RULES = [
  ['Suggest a handover', 'The item fits, and the person getting it is not already in another chain.'],
  ['Share where somebody is', 'Only with the person bringing the item, only after both said yes, and only when the handover before theirs is done.'],
  ['Mark a handover as done', 'Only the person who received it, or whoever answers for them. The agent cannot.'],
  ['Send a message', 'Never to someone who asked us to stop.'],
]

export function How() {
  return (
    <main>
      <section className="paper page">
        <h1>How it works</h1>
        <p className="lead">The agent handles people. Plain code handles anything that must never be wrong.</p>

        <h2>From one message to a finished chain</h2>
        <ol className="stages">
          <li>
            <h3>You write the way you talk</h3>
            <p>"Beti ka sweater chhota ho gaya." The agent works out what you have and what you need. If the size is missing, it asks.</p>
          </li>
          <li>
            <h3>A search finds the chain</h3>
            <p>People outside in the cold come first, then children and older people, then everyone else. The same neighbourhood always gives the same answer.</p>
          </li>
          <li>
            <h3>The agent runs the handovers</h3>
            <p>It asks each person, passes on a time and a place, and reminds anyone who has gone quiet. It writes in Hindi, Hinglish or English.</p>
          </li>
          <li>
            <h3>Someone drops out</h3>
            <p>Code lists the best repairs that are still possible. The agent compares them, chooses one and says why.</p>
          </li>
        </ol>

        <h2>What the agent may never do</h2>
        <p>These rules are written in Cedar and checked before the action happens. Nothing the agent writes can change them.</p>
        <dl className="rules">
          {RULES.map(([what, when]) => (
            <div key={what}>
              <dt>{what}</dt>
              <dd>{when}</dd>
            </div>
          ))}
        </dl>

        <h2>If every model is down</h2>
        <p>
          A keyword reader takes over for simple replies like "haan", "nahi" and "mil gaya", so a handover that has started can
          still finish.
        </p>
        <Link href="/try" className="button main">Try it</Link>
      </section>
    </main>
  )
}
