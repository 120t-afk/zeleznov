"""Your hand-picked newspaper texts (data/content.json) and the helpers that fit them to the day."""
import json
import pathlib
import random
import re

import names
from util import EXTRA, clamp, pick

C = json.loads((pathlib.Path(__file__).parent / "data" / "content.json").read_text(encoding="utf-8"))

# topic: (district id or None for random, jobs, months it fits or None, plan figure or None)
TOPIC_META = {
    "steel plan": ("steel", ["smelter", "furnace tapper", "crane operator"], None, "steel"),
    "coal quota": ("coal", ["master hewer", "pithead clerk", "lamp-room keeper"], None, "coal"),
    "collective fields": ("fields", ["tractor driver", "granary keeper", "farm bookkeeper"], range(6, 12), "grain"),
    "rail yard and customs": ("rail", ["signalman", "customs clerk", "shunting foreman"], None, None),
    "press quarter": ("univ", ["typesetter", "proofreader", "print-hall foreman"], None, None),
    "neighbour visit": ("rail", ["interpreter", "host official", "guide"], None, None),
    "loans and radio": (None, ["radio mechanic", "clerk", "tram conductor"], None, None),
    "savings in crowns": ("market", ["savings clerk", "cashier"], None, None),
    "old town market": ("market", ["stallholder", "baker", "greengrocer"], None, None),
    "shops and rations": ("market", ["shop assistant", "counter clerk"], None, None),
    "trams": ("rail", ["tram conductor", "tram driver"], None, None),
    "housing repairs": (None, ["roofer", "joiner", "housing inspector"], None, None),
    "schools and languages": ("univ", ["teacher", "school director"], None, None),
    "streets and winter roads": ("market", ["street sweeper", "lamplighter"], (11, 12, 1, 2, 3), None),
    "house of culture": ("univ", ["cultural officer", "librarian", "lecturer"], None, None),
    "kino pokrok": ("market", ["projectionist"], None, None),
    "miners' choir": ("coal", ["choirmaster", "hewer", "pit mechanic"], None, None),
}
NEIGHBOURS = ["Karpatia", "Dravia", "Alpenland", "Westmark"]


def numbered(template, rng):
    """Turn each {n} into its own number, the second one a little bigger than the first."""
    state = {"count": 0, "first": rng.randint(2, 9)}
    vals = {}

    def repl(_):
        state["count"] += 1
        c = state["count"]
        vals[f"n{c}"] = (state["first"] if c == 1 else state["first"] + rng.randint(2, 8) if c == 2 else rng.randint(3, 12))
        return "{n%d}" % c

    return re.sub(r"\{n\}", repl, template), vals


def season_of(month):
    return "winter" if month in (12, 1, 2) else "spring" if month in (3, 4, 5) else "summer" if month in (6, 7, 8) else "autumn"


def topic_ok(topic, month):
    months = TOPIC_META[topic][2]
    return months is None or month in months


def topic_params(state, cfg, topic):
    """Same people, places and numbers in the morning paper and the leaflet of one day."""
    rng = random.Random(f"topic-{cfg['seed']}-{state['day']}-{topic}")
    did, jobs, _, plan = TOPIC_META[topic]
    did = did or pick(rng, [dd["id"] for dd in cfg["districts"]])
    dname = next(dd["name"] for dd in cfg["districts"] if dd["id"] == did)
    ls = state["lie_strength"]
    f = sum(state["fulfil_hist"]) / len(state["fulfil_hist"])
    if plan in ("steel", "coal"):
        pct = round(100 * f * (1 + 0.25 * ls))
    elif plan == "grain":
        pct = round(100 * min(1.2, state["metrics"].get("food_ratio", 1.0)) * (1 + 0.2 * ls))
    else:
        pct = rng.randint(3, 14)
    return rng, {"name": names.person(rng), "job": pick(rng, jobs), "district": dname,
                 "neighbour": pick(rng, NEIGHBOURS), "pct": pct}


def culture_status(item, profile, kind):
    """supported / tolerated / banned, decided by where the work comes from and who governs."""
    rng = random.Random(f"status-{item['title']}-{profile}")
    origin = item.get("origin") or pick(random.Random(f"origin-{item['title']}"), ["own", "own", "union", "karpatia", "dravia"])
    table = {
        "own": {"hardliner": (0.75, 0.23), "technocrat": (0.55, 0.42), "reformer": (0.35, 0.58)},
        "union": {"hardliner": (0.80, 0.19), "technocrat": (0.60, 0.38), "reformer": (0.35, 0.60)},
        "karpatia": {"hardliner": (0.30, 0.55), "technocrat": (0.25, 0.65), "reformer": (0.20, 0.70)},
        "dravia": {"hardliner": (0.05, 0.35), "technocrat": (0.10, 0.50), "reformer": (0.15, 0.65)},
        "westmark": {"hardliner": (0.0, 0.05), "technocrat": (0.0, 0.20), "reformer": (0.0, 0.55)},
    }
    s, t = table[origin][profile]
    x = rng.random()
    return "supported" if x < s else "tolerated" if x < s + t else "banned"
