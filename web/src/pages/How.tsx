import { Link } from 'wouter'
import { CODE } from '../links'

const RULES = [
  ['Suggest a handover', 'The item fits, and the person getting it is not already in another chain.'],
  ['Share where somebody is', 'Only with the person bringing the item, only after both said yes, and only when the handover before theirs is done.'],
  ['Mark a handover as done', 'Only the person who received it, or whoever answers for them. The agent cannot.'],
  ['Let the others wait longer', 'Once per person. Never when somebody in the chain is outside on a dangerously cold night.'],
  ['Send a message', 'Never to someone who asked us to stop.'],
]

const ASKS = [
  ['Search for ways to carry on', 'As often as it likes: any length, shorter, or without somebody who makes it shaky.'],
  ['Look at what a person did before', 'Handovers done, times they pulled out after saying yes, times they never answered.'],
  ['Look at how earlier repairs turned out', 'In this neighbourhood, long repairs might hold or keep breaking.'],
  ['Check tonight', 'How cold it gets and how late it is.'],
  ['Ask somebody once more', 'If they have only gone quiet and usually come through.'],
]

const WRITE = [
  ['API Gateway and Lambda', 'Telegram hands over your message. It goes straight into a queue, so nothing is lost if a later step is slow.'],
  ['SQS FIFO', 'Messages from one district are handled in order, and a repeated one is dropped.'],
  ['Amazon Location Service', 'If you shared a pin, it becomes a district and a rough area. That decides which neighbours you can be matched with.'],
  ['Lambda, Strands Agents and Cedar', 'The agent reads your message and uses its tools. Cedar checks every action before it happens.'],
  ['DynamoDB transactions', 'The new state, the replies to send and a mark that your message was handled are saved together or not at all. Two chains can never claim the same person.'],
  ['DynamoDB Streams and Lambda', 'Only once everything is saved do the replies go out to you and the others in your chain.'],
]
const WAIT = [
  ['Step Functions', 'Every chain gets its own run. It sleeps, looks at who has not answered, and wakes the agent if somebody has gone quiet. Sleeping costs nothing.'],
  ['EventBridge Scheduler', 'At 5:30 every evening, every district with people in it checks its own forecast for the night.'],
]

const Stops = ({ of }: { of: string[][] }) => (
  <ol className="stops">
    {of.map(([service, does]) => (
      <li key={service}>
        <h4>{service}</h4>
        <p>{does}</p>
      </li>
    ))}
  </ol>
)

const Pairs = ({ of }: { of: string[][] }) => (
  <dl className="rules">
    {of.map(([what, when]) => (
      <div key={what}>
        <dt>{what}</dt>
        <dd>{when}</dd>
      </div>
    ))}
  </dl>
)

export function How() {
  return (
    <main>
      <section className="paper page wide">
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
            <p>It asks each person, passes on a time and a place, and reminds anyone who has gone quiet, each in their own language.</p>
          </li>
          <li>
            <h3>Someone drops out</h3>
            <p>A second agent takes over. It looks into what happened, decides whether to wait or go around them, and says why.</p>
          </li>
        </ol>

        <div className="beside">
          <div>
            <h2>What it does when a chain breaks</h2>
            <p>
              Nobody hands the agent a list to pick from. It chooses its own steps, in its own order, and stops when it knows
              enough. Code works out how likely each way is to hold, and the agent weighs that against what the numbers leave out.
            </p>
          </div>
          <div>
            <Pairs of={ASKS} />
            <p className="after">
              It remembers how every decision ended, so the next one starts with more to go on. Saying no when first asked never
              counts against anybody, and nobody loses their place for having let a chain down. Whatever it decides is checked
              link by link before it happens, and it cannot give up a way that reaches somebody outside for one that does not.
            </p>
          </div>
        </div>

        <div className="beside">
          <div>
            <h2>What the agent may never do</h2>
            <p>These rules are written in Cedar and checked before the action happens. Nothing the agent writes can change them.</p>
          </div>
          <Pairs of={RULES} />
        </div>

        <h2 id="aws">Follow one message through AWS</h2>
        <p>Nothing runs while nobody is writing, so an idle neighbourhood costs almost nothing.</p>
        <div className="journey">
          <div>
            <h3>When you write</h3>
            <Stops of={WRITE} />
          </div>
          <div>
            <h3>While everyone waits</h3>
            <Stops of={WAIT} />
            <h3 className="also">Holding it together</h3>
            <p>
              Keys stay in Parameter Store. Voice notes pass through S3 and are deleted once read. X-Ray traces every step,
              CloudWatch raises an alarm if a message gets stuck, and one SAM template builds all of it in Mumbai.
            </p>
            <p><a href={CODE}>See the code and the template</a></p>
          </div>
        </div>

        <h2>If every model is down</h2>
        <p>
          A keyword reader takes over for simple replies like "haan", "nahi" and "mil gaya", and a broken chain takes the way
          with the best estimate. A handover that has started can always finish.
        </p>
        <Link href="/try" className="button main">Try it</Link>
      </section>
    </main>
  )
}
