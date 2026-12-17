# Silsila

One spare jacket can warm more than one person. Aarav's new jacket frees his old one, which fits Riya. Hers fits Kabir. The last one reaches a child sleeping at the station, who had nothing to swap.

**[Try it](https://6qg0xaepth.execute-api.ap-south-1.amazonaws.com/try)** with an invented neighbourhood. No sign-up.

Silsila finds these chains in a neighbourhood, runs the handovers over chat in Hindi, Hinglish or English, and finds another way when somebody drops out.

**The rule everything rests on:** you give yours away only after yours has arrived. A chain can break, but nobody ends up colder than they started.

## How it works

1. **Listener.** A [Strands](https://strandsagents.com) agent reads one person's message and acts with tools that only work for that person. It never sees anybody else's details.
2. **Finder.** Plain code picks the chains. People outside are matched first, then each chain is searched exactly with branch and bound.
3. **Mender.** When a chain breaks, code lists the best repairs that are still possible. A second agent compares them, picks one and says why. If it picks something invalid, the best-scoring repair is used.
4. **Rules.** [Cedar](https://www.cedarpolicy.com) checks every action that matters. Nobody's location is shared before both people say yes, and only the person receiving an item can say it arrived.
5. **Fallback.** If every model is down, a keyword reader handles simple replies so a handover can still finish.

## On AWS

```mermaid
flowchart LR
  T[Telegram] --> G[API Gateway] --> Q[SQS FIFO] --> W[Worker Lambda]
  B[Website] --> G --> P[Site Lambda]
  G --> A[Try it Lambda] --> D
  W -- one transaction --> D[(DynamoDB)]
  D -- stream --> S[Sender Lambda] --> T
  W -- one run per chain --> F[Step Functions] --> C[Check Lambda] --> D
  E[EventBridge Scheduler] -- before dark --> N[Cold night check] --> D
```

- **DynamoDB transactions** save the new state, mark the message as handled and queue the replies together. If two people accept the same thing at once, the slower write loses, reloads and decides again.
- **SQS FIFO** keeps each neighbourhood's messages in order and drops repeats.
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

To deploy: `python infra/build.py`, then `sam deploy --guided -t infra/template.yaml`. The website and the API share one address.
