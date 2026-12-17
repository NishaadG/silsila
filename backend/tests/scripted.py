"""A model that follows a script, so the agent loop can be tested without a network."""

import json

from strands.models import Model

from silsila.agent import Brain


class Scripted(Model):
    """Each turn is text, a list of (tool, input) calls, or an exception to raise."""

    def __init__(self, turns):
        self.turns, self.seen = list(turns), []

    def update_config(self, **_):
        pass

    def get_config(self):
        return {}

    def structured_output(self, *_, **__):
        raise NotImplementedError

    async def stream(self, messages, tool_specs=None, system_prompt=None, **_):
        self.seen.append({"messages": json.loads(json.dumps(messages)), "system": system_prompt})
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        yield {"messageStart": {"role": "assistant"}}
        if isinstance(turn, str):
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": turn}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
            return
        for n, (name, given) in enumerate(turn):
            yield {"contentBlockStart": {"start": {"toolUse": {"name": name, "toolUseId": f"{name}-{len(self.seen)}-{n}"}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(given)}}}}
            yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use"}}


def brain(*turns, name="scripted"):
    model = Scripted(turns)
    return Brain(name, lambda: model), model
