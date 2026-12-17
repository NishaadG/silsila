# Silsila

One spare jacket can warm more than one person. Aarav's new jacket frees his old one, which fits Riya. Hers fits Kabir. The last one reaches a child sleeping at the station, who had nothing to swap.

**[Message the bot](https://t.me/silsila_india_bot)** on Telegram, or **[Try it](https://6qg0xaepth.execute-api.ap-south-1.amazonaws.com/try)** with an invented neighbourhood. No sign-up.

Silsila finds these chains anywhere in India, runs the handovers over chat, and finds another way when somebody drops out. It writes in Hindi, Hinglish, English, Marathi, Punjabi, Bengali and Gujarati, and each person picks their own language when they start. `/language` changes it.

**The rule everything rests on:** you give yours away only after yours has arrived. A chain can break, but nobody ends up colder than they started.

## How it works

1. **Listener.** A [Strands](https://strandsagents.com) agent reads one person's message and acts with tools that only work for that person. It never sees anybody else's details.
2. **Finder.** Plain code picks the chains. People outside are matched first, then each chain is searched exactly with branch and bound.
3. **Mender.** When a chain breaks, code lists the best repairs that are still possible. A second agent compares them, picks one and says why. If it picks something invalid, the best-scoring repair is used.
4. **Rules.** [Cedar](https://www.cedarpolicy.com) checks every action that matters. Nobody's location is shared before both people say yes, and only the person receiving an item can say it arrived.
5. **Checks on the model.** If it says something was saved but did not save it, code saves it. If every model is down, a keyword reader handles Hindi, Hinglish and English, and the reply buttons work in every language.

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

On 60 short messages in Hindi, Hinglish and English, written and labelled by the author, Gemini 3.5 Flash-Lite did the right thing for 56 (three of the 60 timed out and went to the keyword reader). The keyword reader alone gets 48. It is a small set, so treat it as a check and not a benchmark.

## Run it

```
cd backend && uv sync
uv run pytest
uv run python -m silsila.simulate          # writes results/simulation.json
uv run python evals/run.py                 # how well messages are understood
uv run uvicorn silsila.app:app --port 8010

cd web && npm install && npm run dev       # in a second terminal
```

It works without any keys, using the keyword reader. Copy `.env.example` to see which settings turn models and Telegram on.

To deploy: `python infra/build.py`, then `sam deploy --guided -t infra/template.yaml`. The website and the API share one address. Keys go in Parameter Store under `/silsila`, and `python infra/bot.py` connects the Telegram bot.
