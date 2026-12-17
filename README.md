# Silsila

One spare jacket can warm more than one person. Aarav's new jacket frees his old one, which fits Riya. Hers fits Kabir. The last one reaches someone who had nothing.

Silsila finds these chains in a neighbourhood, runs the handovers over chat, and repairs the chain when somebody drops out.

**The rule everything rests on:** you give yours away only after yours has arrived. A chain can break, but nobody ends up colder than they started.

## Run the tests

```
cd backend
uv sync
uv run pytest
uv run python -m silsila.simulate
```

## What is here

| File | What it does |
| --- | --- |
| `finder.py` | Picks the chains. People outside are matched first, then each chain is searched exactly |
| `run.py` | Runs a chain one handover at a time and lists valid repairs |
| `book.py` | Who was asked, who agreed, who went quiet |
| `policies.cedar` | What the agent may never do, such as share an address early |
| `desk.py` | What one sender can do. Every action is tied to their account |
| `reader.py` | Reads simple Hindi, Hinglish and English replies without a model |
| `simulate.py` | Compares chains with one-to-one giving |
