"""The day's events: detection, ranking and bookkeeping."""
from util import pick


def add(state, kind, importance, **params):
    state["events"].append({"kind": kind, "importance": round(importance, 2), "params": params})
    year = state.setdefault("tally", {}).setdefault(str(state.get("year", 0)), {})
    year[kind] = year.get(kind, 0) + 1


def top(state, n):
    return sorted(state["events"], key=lambda e: -e["importance"])[:n]


def detect(state, cfg, rng):
    """Strikes, accidents, epidemics and famine warnings."""
    ds, lv = state["districts"], state["levels"]
    names = {dd["id"]: dd["name"] for dd in cfg["districts"]}
    for did, d in ds.items():
        if not d["on_strike"] and d["strike"] > 0.25:
            d["on_strike"] = True
            add(state, "strike_start", 0.8, district=names[did])
        elif d["on_strike"] and d["strike"] < 0.12:
            d["on_strike"] = False
            add(state, "strike_end", 0.5, district=names[did])
    if rng.random() < 0.02 * max(0.0, 1.5 - min(lv["industry"], 1.3)):
        n = rng.randint(3, 18)
        state["extra_deaths"] += n
        ds["coal"]["trust"] = max(0.0, ds["coal"]["trust"] - 0.03)
        add(state, "mine_accident", 0.6 + n / 40, n=n, district=names["coal"])
    if state["epidemic"] > 0:
        state["epidemic"] -= 1
    elif rng.random() < 0.004 * max(0.0, 1.5 - min(lv["healthcare"], 1.3)):
        state["epidemic"] = 14
        add(state, "epidemic_start", 0.75)
    if state["reserve"] < 10 and not state["famine_flag"]:
        state["famine_flag"] = True
        add(state, "famine_warning", 0.85, days=int(state["reserve"]))
    elif state["reserve"] > 25:
        state["famine_flag"] = False
