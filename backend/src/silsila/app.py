"""The web API. Runs on Lambda in production and under uvicorn locally."""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import demo
from .models import brains
from .run import RuleBroken
from .store import Conflict, Missing, open_store
from .town import Town
from .view import demo_view

app = FastAPI(title="Silsila", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["content-type"])
store = open_store()


class Said(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class Who(BaseModel):
    who: str = Field(max_length=20)


class Where(BaseModel):
    city: str = Field("delhi", pattern=f"^({'|'.join(demo.CITIES)})$")


class Wait(BaseModel):
    minutes: int = Field(ge=5, le=180)


def _change(town_id: str, act: Callable[[Town], object]) -> dict:
    def change(town: Town) -> list:
        act(town)
        return []  # the demo's neighbours are invented, so nothing is really sent

    try:
        return demo_view(store.change(f"try-{town_id}", change))
    except Missing:
        raise HTTPException(404, "This evening is over. Start a new one.") from None
    except RuleBroken as problem:
        raise HTTPException(409, str(problem)) from None
    except Conflict:
        raise HTTPException(409, "Two things happened at once. Try again.") from None


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "models": [b.name for b in brains()]}


@app.post("/api/try", status_code=201)
def start(where: Where | None = None) -> dict:
    town = demo.new_town(uuid4().hex[:12], (where or Where()).city)
    store.add(town, days=1)
    return demo_view(town)


@app.get("/api/try/{town_id}")
def look(town_id: str) -> dict:
    try:
        return demo_view(store.get(f"try-{town_id}"))
    except Missing:
        raise HTTPException(404, "This evening is over. Start a new one.") from None


@app.post("/api/try/{town_id}/say")
def say(town_id: str, said: Said) -> dict:
    return _change(town_id, lambda town: demo.talk(town, said.text))


@app.post("/api/try/{town_id}/step")
def step(town_id: str) -> dict:
    return _change(town_id, demo.step)


@app.post("/api/try/{town_id}/drop")
def drop(town_id: str, body: Who) -> dict:
    return _change(town_id, lambda town: demo.drop(town, body.who))


@app.post("/api/try/{town_id}/wait")
def wait(town_id: str, body: Wait) -> dict:
    return _change(town_id, lambda town: demo.wait(town, body.minutes))


@app.post("/api/try/{town_id}/cold")
def cold(town_id: str) -> dict:
    return _change(town_id, demo.make_it_cold)
