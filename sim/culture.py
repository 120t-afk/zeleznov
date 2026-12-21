"""Invented films, books and music, each with a run so they stay in the papers for a while."""
import json
import pathlib

import names
from util import pick

DATA = json.loads((pathlib.Path(__file__).parent / "data" / "culture.json").read_text(encoding="utf-8"))


def _fill(rng, pattern):
    return pattern.format(adj=pick(rng, DATA["adj"]), noun=pick(rng, DATA["noun"]), noun2=pick(rng, DATA["noun"]),
                          place=pick(rng, DATA["place"]), season=pick(rng, DATA["season"]))


def _origin(rng):
    o = DATA["origins"]
    return rng.choices(o, weights=[x["weight"] for x in o])[0]


def new_film(rng, day):
    o = _origin(rng)
    return {"title": _fill(rng, pick(rng, DATA["film_patterns"])), "who": names.person(rng), "origin": o["key"],
            "studio": o["label"], "until": day + rng.randint(7, 14), "blurb": _fill(rng, pick(rng, DATA["film_blurbs"]))}


def new_book(rng, day):
    o = _origin(rng)
    return {"title": _fill(rng, pick(rng, DATA["book_patterns"])), "who": names.person(rng), "origin": o["key"],
            "kind": pick(rng, DATA["book_kinds"]), "until": day + rng.randint(14, 35)}


def new_music(rng, day):
    who = pick(rng, DATA["ensembles"]) if rng.random() < 0.5 else names.person(rng)
    return {"title": _fill(rng, pick(rng, DATA["music_patterns"])), "who": who,
            "venue": pick(rng, DATA["venues"]), "until": day + rng.randint(2, 8)}


def refresh(state, rng, day):
    c = state.setdefault("culture", {"films": [], "books": [], "music": []})
    for kind, make, target in (("films", new_film, 5), ("books", new_book, 4), ("music", new_music, 2)):
        c[kind] = [x for x in c[kind] if x["until"] >= day]
        while len(c[kind]) < target:
            item = make(rng, day)
            if item["title"] not in [x["title"] for x in c[kind]]:
                c[kind].append(item)
