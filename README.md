# Silsila

One spare jacket can warm more than one person. Aarav's new jacket frees his old one, which fits Riya. Hers fits Kabir. The last one reaches a child sleeping at the station, who had nothing to swap.

**[Message the bot](https://t.me/silsila_india_bot)** on Telegram, or **[Try it](https://6qg0xaepth.execute-api.ap-south-1.amazonaws.com/try)** with an invented neighbourhood. No sign-up.

Silsila finds these chains anywhere in India, runs the handovers over chat, and finds another way when somebody drops out. It writes in Hindi, Hinglish, English, Marathi, Punjabi, Bengali and Gujarati, and each person picks their own language when they start. `/language` changes it.

**The rule everything rests on:** you give yours away only after yours has arrived. A chain can break, but nobody ends up colder than they started.

## How it works

1. **Listener.** A [Strands](https://strandsagents.com) agent reads one person's message and acts with tools that only work for that person. It never sees anybody else's details.
2. **Finder.** Plain code picks the chains. People outside are matched first, then each chain is searched exactly with branch and bound.
3. **Mender.** When a chain breaks or somebody goes quiet, a second agent works out what to do. Nobody hands it a list. See below.
4. **Rules.** [Cedar](https://www.cedarpolicy.com) checks every action that matters. Nobody's location is shared before both people say yes, and only the person receiving an item can say it arrived. If the giver says "done", the agent tries, Cedar refuses, and the bot asks the receiver instead.
5. **Checks on the model.** If it says something was saved but did not save it, code saves it. If every model is down, a keyword reader handles Hindi, Hinglish and English, and the reply buttons work in every language.

## When a chain breaks

The mender starts with the facts and chooses its own next steps, in any order:

| Tool | What it is for |
| --- | --- |
| `find_ways` | Search for ways to carry on, as often as it likes: any length, shorter, or without somebody who makes it shaky |
| `check_person` | Handovers done, times they pulled out after saying yes, times they never answered |
| `past_repairs` | How earlier decisions in this neighbourhood ended |
| `check_tonight` | The forecast and how late it is |
| `ask_again` | Give somebody who went quiet one more chance. This decides |
| `choose_repair` | Take one of the ways it found, and say why. This decides |

Code works out how likely each way is to hold, so the agent does no sums. It weighs that against what the numbers leave out. Those odds start from a guess, three in four for somebody new, and have not been fitted to real chains.

**It learns.** Every decision is kept with how it ended, and so is what each person did. Saying no when first asked never counts against anybody, and a poor record never costs anybody their place on the list.

**It is not trusted.** A repair is checked link by link before it happens. It cannot give up a way that reaches somebody outside for one that does not. Cedar decides whether the others may be kept waiting. People are numbers to it, with no names or places. If it fails or takes too long, the way with the best estimate is used.

## On AWS

```mermaid
flowchart LR
  T[Telegram] --> G[API Gateway] --> Q[SQS FIFO] --> W[Worker Lambda]
  B[Website] --> G --> P[Site Lambda]
  G --> A[Try it Lambda] --> D
  W -- one transaction --> D[(DynamoDB)]
  D -- stream --> S[Sender Lambda] --> T
  W -- one run per chain --> F[Step Functions] --> C[Check Lambda] --> D
  W -- where is this? --> L[Amazon Location]
  E[EventBridge Scheduler] -- before dark --> M[Step Functions: every town] --> N[Cold night check] --> D
```

- **DynamoDB transactions** save the new state, mark the message as handled and queue the replies together. If two people accept the same thing at once, the slower write loses, reloads and decides again.
- **Amazon Location** turns a shared pin into a district and a rough area. Each district is its own town, with its own people, chains and weather, so a new one starts by itself when the first person writes from there. Handovers stay within 5 km, so two neighbours on either side of a district line are not matched. Delhi and Mumbai are each kept whole.
- **SQS FIFO** keeps each town's messages in order and drops repeats.
- **Step Functions** runs once per chain and sleeps between looks, so waiting for a reply costs nothing.

## What we measured

Simulated neighbourhoods of 200 people with about 30 spare items, averaged over 20 runs:

| People drop out | One-to-one giving | Chains, never repaired | Chains, repaired |
| --- | --- | --- | --- |
| 0% | 30 warmer | 113 | 113 |
| 10% | 30 | 85 | 109 |
| 20% | 30 | 66 | 104 |
| 30% | 30 | 48 | 96 |

Chains do **not** reach more people outside than one-to-one giving. They reach about the same number, slightly fewer when many people drop out (17 against 19 at 30%). The gain is everyone in between.

On 60 short messages in Hindi, Hinglish and English, written and labelled by the author, Gemini 3.5 Flash-Lite did the right thing for 58 (four of the 60 timed out and went to the keyword reader; two earlier runs got 56 and 57). The keyword reader alone gets 48. It is a small set, so treat it as a check and not a benchmark.

For repairs, the author wrote 24 situations with sensible answers before any model saw them. Twelve were never used to improve the agent.

| Who decides | First 12 | Kept aside 12 |
| --- | --- | --- |
| The agent (gpt-oss-20b) | 11 | 12 |
| Always the best estimate, no model | 9 | 11 |
| Always the way that reaches the most people | 6 | 5 |

Most of the gain comes from the odds that code works out. The agent adds the cases the numbers miss, mostly knowing when to wait and when long repairs keep breaking. In 5 of the 24 the model ran out of time or free quota and the estimate was used. The first version of the agent did the odds itself and scored 5 of the first 12, worse than both. One run, small set.

## Run it

```
cd backend && uv sync
uv run pytest
uv run python -m silsila.simulate          # writes results/simulation.json
uv run python evals/run.py                 # how well messages are understood
uv run python evals/repairs.py             # how sensible the repairs are
uv run uvicorn silsila.app:app --port 8010

cd web && npm install && npm run dev       # in a second terminal
```

It works without any keys, using the keyword reader. Copy `.env.example` to see which settings turn models and Telegram on.

To deploy: `python infra/build.py`, then `sam deploy --guided -t infra/template.yaml`. The website and the API share one address. Keys go in Parameter Store under `/silsila`, and `python infra/bot.py` connects the Telegram bot.
