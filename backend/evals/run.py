"""Scores how well messages are understood.

  uv run python evals/run.py              the keyword reader alone
  uv run python evals/run.py MODEL_NAME   one of the models set up in the environment

The messages and answers were written by the author, so this is a check, not a benchmark.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

from silsila import demo
from silsila.agent import answer, brains
from silsila.town import Town

HERE = Path(__file__).parent
MENDING = {"find_ways", "check_person", "past_repairs", "check_tonight", "ask_again", "choose_repair"}
NOW = datetime(2026, 12, 19, 20, 0)
SAME = {  # what the keyword reader calls the same actions
    "save_outgrown": "save_need", "offer_saved": "save_offer", "need_saved": "save_need", "agreed": "agree", "noted": "decline",
    "received": "got_it", "left": "stop_messages", "meeting_suggested": "suggest_meeting", "meeting_agreed": "agree",
}  # fmt: skip


def scene(state: str) -> Town:
    town = demo.new_town("eval")
    if state == "new":
        return town
    demo.talk(town, "beti ka sweater chhota ho gaya, ab 12 saal ki hai", [])
    demo.talk(town, "10 size", [])
    if state == "asked":
        return town
    while demo.step(town):
        pass
    demo.talk(town, "haan", [])
    demo.step(town)
    demo.talk(town, "haan", [])
    if state == "giving":
        demo.talk(town, "mil gaya", [])
    return town


def did(reply, text: str, town: Town) -> str:
    for step in reply.steps:
        if step.ok and step.tool not in MENDING | {"my_chain"}:
            name = SAME.get(step.tool, step.tool)
            if name == "decline" and any(e.note in ("did_not_fit", "bad_item") for e in town.book.events):
                return "report_problem"
            if name == "ask":
                me = town.book.members["riya"].person
                return "ask_where_someone_is" if town.book.unfinished.get("riya", ("",))[0] == "outside" else (
                    "save_need" if me.need and not me.passes_on and not town.book.runs else "nothing")
            return name if name in {*SAME.values(), "report_problem", "ask_where_someone_is"} else "nothing"
    return "nothing"


def main() -> None:
    chosen = sys.argv[1] if len(sys.argv) > 1 else None
    models = [b for b in brains() if b.name == chosen]
    if chosen and not models:
        sys.exit(f"{chosen} is not set up. Available: {[b.name for b in brains()]}")
    rows, right, fell_back, took = [], 0, 0, []
    for line in (HERE / "messages.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        state, text, expected, kind, size = (part.strip() for part in line.split("|"))
        town = scene(state)
        began = time.monotonic()
        reply = answer(town.book, "riya", text, NOW, models=models)
        took.append(time.monotonic() - began)
        me, actual = town.book.members["riya"].person, did(reply, text, town)
        got = None
        if actual == "save_offer" and me.passes_on:
            got = (me.passes_on.kind, me.passes_on.size or "")
        elif actual == "save_need" and me.need:
            got = (kind if kind in me.need.kinds else "other", me.need.size or "")
        ok = actual == expected and (got is None or got == (kind, size))
        right += ok
        fell_back += bool(models) and reply.by == "keywords"
        rows.append({"state": state, "text": text, "expected": expected, "did": actual, "ok": ok, "reply": reply.text})
        if not ok:
            print(f"  wanted {expected:22} got {actual:22} {got or ''} | {text}")
        if models:
            time.sleep(4)  # free limits
    name = chosen or "keywords"
    took.sort()
    summary = {
        "reader": name, "right": right, "of": len(rows), "fell_back_to_keywords": fell_back,
        "median_seconds": round(took[len(took) // 2], 2), "on": datetime.now().date().isoformat(), "messages": rows,
    }  # fmt: skip
    out = HERE.parent / "results" / f"messages-{name.replace('/', '-')}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{name}: {right} of {len(rows)}, fell back {fell_back} times")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
