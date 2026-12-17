import type { Chain, LinkState, Person } from './types'

/** The line on the home page. Invented people, played on a loop. */

const who = (id: string, name: string, area: string, outside = false): Person => ({
  id, name, area, outside, child: false, through: null, needs: null, gives: null, warm: false, stopped: false,
})

export const STORY_PEOPLE = [
  who('aarav', 'Aarav', 'Patel Nagar'),
  who('riya', 'Riya', 'Karol Bagh'),
  who('kabir', 'Kabir', 'Paharganj'),
  who('zoya', 'Zoya', 'Jama Masjid'),
  who('meena', 'Meena', 'Daryaganj'),
  who('child', 'A child', 'New Delhi station', true),
]

const GIVES: Record<string, [string, string]> = {
  aarav: ['jacket', '12'], riya: ['sweater', '10'], kabir: ['sweater', '8'], zoya: ['jacket', '8'], meena: ['sweater', '6'],
}

function chain(people: string[], states: LinkState[]): Chain {
  return {
    id: 'story',
    people,
    done: states.filter((s) => s === 'done').length,
    finished: states.every((s) => s === 'done'),
    links: people.slice(1).map((to, i) => {
      const from = people[i]
      const [kind, size] = GIVES[from]
      return { from, to, kind, size, km: 1, state: states[i], yes: states[i] === 'asked' ? [] : [from, to] }
    }),
  }
}

const FIRST = ['aarav', 'riya', 'kabir', 'meena', 'child']
const AGAIN = ['aarav', 'riya', 'zoya', 'meena', 'child']

export const STORY: { chain: Chain; says: string; ms: number }[] = [
  { chain: chain(FIRST, ['asked', 'asked', 'asked', 'asked']), says: 'Aarav got a new jacket. His old one fits Riya, hers fits Kabir, and so on down the line.', ms: 5200 },
  { chain: chain(FIRST, ['agreed', 'agreed', 'agreed', 'agreed']), says: 'Everyone says yes.', ms: 2600 },
  { chain: chain(FIRST, ['done', 'agreed', 'agreed', 'agreed']), says: 'Riya gets hers. Only now does she give her old one away.', ms: 3600 },
  { chain: chain(AGAIN, ['done', 'asked', 'asked', 'agreed']), says: 'Kabir drops out. The agent finds another way, through Zoya.', ms: 5600 },
  { chain: chain(AGAIN, ['done', 'done', 'agreed', 'agreed']), says: 'The chain carries on.', ms: 2600 },
  { chain: chain(AGAIN, ['done', 'done', 'done', 'done']), says: 'Four people are warmer. The last one had nothing.', ms: 6000 },
]
