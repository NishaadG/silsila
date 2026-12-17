"""Rough area names, so nobody is shown anybody's exact location."""

from __future__ import annotations

from .domain import Person, distance_km

AREAS = {
    "Shivajinagar": (18.5314, 73.8446), "Deccan": (18.5167, 73.8411), "Kothrud": (18.5074, 73.8077),
    "Karve Nagar": (18.4898, 73.8200), "Warje": (18.4827, 73.8016), "Sinhagad Road": (18.4780, 73.8230),
    "Swargate": (18.5018, 73.8636), "Katraj": (18.4575, 73.8677), "Bibwewadi": (18.4710, 73.8640),
    "Kasba Peth": (18.5209, 73.8577), "Sadashiv Peth": (18.5105, 73.8475), "Camp": (18.5122, 73.8790),
    "Pune Station": (18.5289, 73.8744), "Koregaon Park": (18.5362, 73.8940), "Yerawada": (18.5520, 73.8830),
    "Viman Nagar": (18.5679, 73.9143), "Kharadi": (18.5515, 73.9348), "Hadapsar": (18.5089, 73.9260),
    "Kondhwa": (18.4770, 73.8907), "Aundh": (18.5590, 73.8078), "Baner": (18.5590, 73.7868),
    "Pashan": (18.5410, 73.7930), "Hinjawadi": (18.5913, 73.7389), "Wakad": (18.5987, 73.7688),
    "Pimpri": (18.6279, 73.8009), "Chinchwad": (18.6476, 73.7848), "Nigdi": (18.6510, 73.7700),
    "Akurdi": (18.6480, 73.7650), "Ravet": (18.6500, 73.7450), "Bhosari": (18.6298, 73.8476),
}  # fmt: skip


def area_of(lat: float, lon: float) -> str:
    here = Person("here", "", lat, lon)
    name, km = min(((n, distance_km(here, Person("there", "", *at))) for n, at in AREAS.items()), key=lambda x: x[1])
    return name if km <= 5 else "your area"
