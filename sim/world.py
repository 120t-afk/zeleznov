"""Builds a new world and advances it by one day."""
import random

import brains
import culture
import demography
import economy
import events
import league
import names
import politics
import story
from util import EXTRA, fictional_date, pick


def make_cast(cfg):
    """Six recurring citizens, one per district, so readers can follow them."""
    rng = random.Random(f"cast-{cfg['seed']}")
    return [{"district": dd["id"], "name": names.person(rng), "job": pick(rng, EXTRA["jobs"][dd["id"]])}
            for dd in cfg["districts"]]


def migrate(state, cfg):
    """Give an older saved city the newer parts, so it can keep living."""
    if len(state.get("demo", {}).get("m", [])) != demography.AGES:
        demography.rebuild(state)
    story.ensure(state)
    state.setdefault("league", league.new_league(cfg))
    state.setdefault("cast", make_cast(cfg))
    for key, value in (("records", {}), ("wx_month", {}), ("rate_hist", {}), ("brain_hist", {}),
                       ("tally", {}), ("year_pop", {}), ("recent_names", []), ("year", 0)):
        state.setdefault(key, value)
    if "culture" not in state:
        culture.refresh(state, random.Random(f"culture-{cfg['seed']}"), state["day"])
    return state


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
    return migrate(state, cfg)


def update_weather_stats(state, cfg, date):
    w = state["weather"]
    w["mm"] = round(max(0.0, w["rain"] - 0.7) * 6, 1)
    month = state["wx_month"].setdefault(f"{date.year}-{date.month:02d}", {"t": 0.0, "n": 0, "mm": 0.0})
    month["t"] += w["temp"]
    month["n"] += 1
    month["mm"] += w["mm"]
    rec = state["records"]
    for key, val, better, what, unit in (
            ("tmax", w["temp"], lambda a, b: a > b, "warmest day on record", "degrees"),
            ("tmin", w["temp"], lambda a, b: a < b, "coldest day on record", "degrees"),
            ("rain", w["mm"], lambda a, b: a > b, "heaviest rain on record", "mm")):
        old = rec.get(key)
        if old is None:
            rec[key] = [val, state["day"]]
        elif better(val, old[0]):
            rec[key] = [val, state["day"]]
            if state["day"] > 40:
                events.add(state, "weather_record", 0.45, what=what, value=f"{val:.0f} {unit}")


def tick(state, cfg):
    state["day"] += 1
    day = state["day"]
    rng = random.Random(f"{cfg['seed']}-{day}")
    date = fictional_date(cfg, day)
    state["year"] = date.year
    state["events"] = []
    state["year_pop"].setdefault(str(date.year), round(sum(d["pop"] for d in state["districts"].values())))
    economy.step_weather(state, rng, date)
    update_weather_stats(state, cfg, date)
    brains.step_all(state, cfg, rng)
    for dd in cfg["districts"]:
        crowd = state["brains"][dd["id"]]
        hist = state["brain_hist"].setdefault(dd["id"], [])
        hist.append(round(sum(b["base"] for b in crowd) / len(crowd), 4))
        del hist[:-150]
    economy.step(state, cfg, rng, date)
    events.detect(state, cfg, rng)
    demography.step(state, cfg, rng, lambda kind, imp, **p: events.add(state, kind, imp, **p))
    politics.step(state, cfg, rng)
    import neighbours
    neighbours.step(state, cfg, rng)
    if date.weekday() == 5:  # Saturday: match day
        league.play(state, cfg, rng, lambda kind, imp, **p: events.add(state, kind, imp, **p))
    culture.refresh(state, rng, day)
    story.step(state, cfg, rng, date)
    for spec in cfg["resources"].values():
        cur = spec["currency"]
        hist = state["rate_hist"].setdefault(cur, [])
        if len(hist) < day:
            hist.append(round(state["rates"].get(cur, spec["base_rate"]), 5))
            del hist[:-60]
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
