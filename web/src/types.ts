export type LinkState = 'asked' | 'agreed' | 'meeting' | 'done'

export type ChainLink = {
  from: string
  to: string
  kind: string
  size: string | null
  km: number
  state: LinkState
  yes: string[]
}

export type Chain = { id: string; people: string[]; done: number; finished: boolean; links: ChainLink[] }

export type Person = {
  id: string
  name: string
  area: string
  outside: boolean
  child: boolean
  through: string | null
  needs: string | null
  gives: { kind: string; size: string | null } | null
  warm: boolean
  stopped: boolean
}

export type ChatLine = { who: 'user' | 'assistant'; text: string; at: string; by: string }
export type TownEvent = { kind: string; who: string | null; at: string; text: string }
export type Step = { at: string; tool: string; result: string; ok: boolean; by: string }
export type Ruling = { action: string; allowed: boolean; by: 'agent' | 'person'; because: Record<string, boolean> }

export type Town = {
  id: string
  city: string
  cities: Record<string, string>
  now: string
  cold: boolean
  you: string
  people: Person[]
  chains: Chain[]
  chats: Record<string, ChatLine[]>
  steps: Step[]
  events: TownEvent[]
  rulings: Ruling[]
  replies: string[]
  can_drop: string[]
  busy: boolean
  turns_left: number
}
