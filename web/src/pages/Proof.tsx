import results from '../../../backend/results/simulation.json'
import { Results } from '../Chart'

const worst = results.rows.at(-1)!
const drop = `${Math.round(worst.dropout * 100)}%`

export function Proof() {
  return (
    <main>
      <section className="paper page">
        <h1>Does it work?</h1>
        <p className="lead">
          In a simulation of {results.people} people with about {Math.round(results.spare_items)} spare items, chains reached
          more than three times as many people as giving each item away once.
        </p>
        <Results />

        <h2>What the simulation does not show</h2>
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

        <h2>What the tests check</h2>
        <ul className="notes">
          <li>The search for a single chain gives the same answer as trying every possibility, on 60 small random neighbourhoods.</li>
          <li>In 300 runs with random trouble at every step, nobody ends up with less than they started with.</li>
          <li>In 60 random evenings, every chain settles and nobody is booked twice.</li>
        </ul>
      </section>
    </main>
  )
}
