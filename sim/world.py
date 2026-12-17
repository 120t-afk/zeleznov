"""Builds a new world and advances it by one day."""
import random

import brains
import demography
import economy
import events
import politics
from util import fictional_date


def new_state(cfg):
    rng = random.Random(cfg["seed"])
    n = cfg["brains_per_district"]
    districts, crowd = {}, {}
    for dd in cfg["districts"]:
        districts[dd["id"]] = {
            "pop": float(dd["population"]), "hunger": 0.2, "wage_gap": 0.4, "fear": 0.35,
            "party": 0.55, "union": 0.55, "national": 0.3, "trust": 0.5, "rumour": 0.2,
            "strike": 0.0, "on_strike": False, "output": float(dd["base_output"]),
            "action": 0.05, "support": 0.5, "informers": 0.1, "whisperers": 0.1}
        crowd[dd["id"]] = brains.new_brains(rng, n)
    total = sum(dd["population"] for dd in cfg["districts"])
    state = {
        "day": 0, "districts": districts, "brains": crowd,
        "levels": {k: 0.9 for k in cfg["budget_lines"]},
        "shares": economy.default_shares(cfg),
        "tech": 1.0, "reserve": 40.0, "weather": {"rain": 1.0, "temp": 10.0, "drought": 0.0},
        "wheat_avg": 80.0, "fulfil_hist": [0.95] * 30,
        "union": {"influence": 0.8, "threat": 0.15, "advisers": 5.0, "defiance": 0.25,
                  "target_defiance": 0.25, "quota": 0.95, "trade_share": 0.8},
        "debt": {"union": 0.0, "west": 0.0}, "loan_pool": 0.0,
        "border": "managed", "profile": "technocrat", "seat": "steel",
        "regime": "Loyal satellite", "autonomy": 42.0, "truth_gap": 20.0, "lie_strength": 0.5,
        "approval": 0.5, "ruled": 0, "radio": 0.0, "epidemic": 0, "extra_deaths": 0, "famine_flag": False,
        "demo": demography.new_demo(total), "neighbours": cfg["neighbours"],
        "metrics": {"revenue": 17.0, "take": 3.0, "available": 14.0, "spend": {}, "out": {}, "food_ratio": 1.0},
        "price_index": {r: 1.0 for r in cfg["resources"]}, "rates": {},
        "events": [], "history": [], "last_edition": {},
    }
    politics.apply_profile(state, cfg, "technocrat")
    return state


def tick(state, cfg):
    state["day"] += 1
    day = state["day"]
    rng = random.Random(f"{cfg['seed']}-{day}")
    date = fictional_date(cfg, day)
    state["events"] = []
    economy.step_weather(state, rng, date)
    brains.step_all(state, cfg, rng)
    economy.step(state, cfg, rng, date)
    events.detect(state, cfg, rng)
    demography.step(state, cfg, rng, lambda kind, imp, **p: events.add(state, kind, imp, **p))
    politics.step(state, cfg, rng)
    import neighbours
    neighbours.step(state, cfg, rng)
    ds, m, dm = state["districts"], state["metrics"], state["demo"]
    n = len(ds)
    state["history"].append({
        "day": day, "date": date.isoformat(), "pop": round(sum(d["pop"] for d in ds.values())),
        "births": dm["births"], "deaths": dm["deaths"], "arrivals": dm["arrivals"], "departures": dm["departures"],
        "steel": round(m["out"]["steel"], 1), "coal": round(m["out"]["coal"], 1), "wheat": round(m["out"]["wheat"], 1),
        "autonomy": state["autonomy"], "truth_gap": state["truth_gap"], "approval": state["approval"],
        "hunger": round(sum(d["hunger"] for d in ds.values()) / n, 3),
        "strike": round(sum(d["strike"] for d in ds.values()) / n, 3),
        "reserve": round(state["reserve"], 1), "fulfil": round(sum(state["fulfil_hist"]) / len(state["fulfil_hist"]), 3),
        "spend": {k: round(v, 3) for k, v in m["spend"].items()}, "revenue": round(m["revenue"], 2),
    })
    state["history"] = state["history"][-120:]
    return state
