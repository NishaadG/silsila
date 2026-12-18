import results from '../../../backend/results/simulation.json'
import agent from '../../../backend/results/repairs-openai-gpt-oss-20b.json'
import estimate from '../../../backend/results/repairs-best-estimate.json'
import longest from '../../../backend/results/repairs-highest-score.json'
import { Results } from '../Chart'

const worst = results.rows.at(-1)!
const drop = `${Math.round(worst.dropout * 100)}%`

export function Proof() {
  return (
    <main>
      <section className="paper page wide">
        <h1>Does it work?</h1>
        <p className="lead">
          In a simulation of {results.people} people with about {Math.round(results.spare_items)} spare items, chains reached
          more than three times as many people as giving each item away once.
        </p>
        <Results />

        <div className="beside">
          <div>
            <h2>What the simulation does not show</h2>
          </div>
          <div>
            <ul className="notes">
              <li>These are invented neighbourhoods, averaged over {results.neighbourhoods} runs. Real people are less predictable.</li>
              <li>
                Chains do not reach more people outside. They reach about the same number, and slightly fewer when many people
                drop out: {worst.chains.outside} against {worst.one_to_one.outside} at {drop}. The gain is everyone in between.
              </li>
              <li>
                Without repairs, chains lose that too. At {drop} they reach only {worst.chains_without_repair.outside} people outside.
              </li>
            </ul>
          </div>
        </div>

        <div className="beside">
          <div>
            <h2>Does the agent decide well?</h2>
            <p>
              We wrote {agent.of_each * 2} situations where a chain is in trouble, and the answers that would be sensible, before any
              model saw them. Half were kept aside and never used to improve the agent.
            </p>
          </div>
          <div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Who decides</th>
                    <th>First {agent.of_each}</th>
                    <th>Kept aside {agent.of_each}</th>
                  </tr>
                </thead>
                <tbody>
                  {([['The agent', agent], ['Always the best estimate', estimate], ['Always the longest chain', longest]] as const).map(([who, r]) => (
                    <tr key={who}>
                      <td>{who}</td>
                      <td>{r.right_first}</td>
                      <td>{r.right_fresh}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="after">
              Most of the gain comes from the odds that code works out. The agent adds the cases numbers miss, like waiting for
              somebody who usually comes through. It ran out of time or free quota in {agent.of_each * 2 - agent.decided_itself} of them, and the
              best estimate was used instead. This is one run on a small set we wrote ourselves.
            </p>
          </div>
        </div>

        <div className="beside">
          <div>
            <h2>What the tests check</h2>
          </div>
          <div>
            <ul className="notes">
              <li>The search for a single chain gives the same answer as trying every possibility, on 60 small random neighbourhoods.</li>
              <li>In 300 runs with random trouble at every step, nobody ends up with less than they started with.</li>
              <li>In 60 random evenings, every chain settles and nobody is booked twice.</li>
            </ul>
          </div>
        </div>
      </section>
    </main>
  )
}
