"""Weather, production, money, budget lines and food."""
import math

from util import clamp, blend

_RAW = {1: .4, 2: .4, 3: .5, 4: .7, 5: .9, 6: 1.1, 7: 1.3, 8: 1.7, 9: 1.8, 10: 1.3, 11: .6, 12: .4}
SEASON = {m: v / (sum(_RAW.values()) / 12) for m, v in _RAW.items()}
FOOD_NORM = 74.0  # normal 30-day average wheat output that feeds the city


def default_shares(cfg):
    total = sum(v["need"] for v in cfg["budget_lines"].values())
    return {k: v["need"] / total for k, v in cfg["budget_lines"].items()}


def step_weather(state, rng, date):
    w = state["weather"]
    w["drought"] = clamp(0.97 * w["drought"] + rng.gauss(0, 0.05), -0.5, 0.6)
    w["rain"] = round(clamp(1.0 + w["drought"] + rng.gauss(0, 0.2), 0.2, 2.0), 2)
    doy = date.timetuple().tm_yday
    w["temp"] = round(9 + 12 * math.sin(2 * math.pi * (doy - 110) / 365) + rng.gauss(0, 2.5), 1)


def step(state, cfg, rng, date):
    lv, ds, u = state["levels"], state["districts"], state["union"]
    w = state["weather"]
    wf = clamp(1 - 0.5 * abs(w["rain"] - 1.05), 0.4, 1.0)
    pop_total = sum(d["pop"] for d in ds.values())
    out, revenue = {}, 0.0
    for dd in cfg["districts"]:
        d, res = ds[dd["id"]], dd["resource"]
        spec = cfg["resources"][res]
        o = dd["base_output"] * (d["pop"] / dd["population"]) * state["tech"]
        o *= 0.75 + 0.25 * min(lv[spec["level"]], 1.2)
        o *= 1 - 0.5 * d["strike"]
        o *= 0.9 + 0.1 * min(lv["healthcare"], 1.2)
        o *= 1 - 0.3 * d["hunger"]
        if state["epidemic"] > 0:
            o *= 0.95
        if res == "wheat":
            o *= wf * SEASON[date.month]
        o *= 1 + rng.gauss(0, 0.02)
        d["output"] = o
        out[res] = o
        sold = state["wheat_avg"] if res == "wheat" else o  # stored grain smooths income
        revenue += sold * cfg["unit_value"] * state["price_index"][res]
    # tribute to the Union, debt service, and loans being spent
    take = revenue * (0.05 + 0.18 * u["influence"]) * (1 - 0.4 * u["defiance"])
    debt = state["debt"]
    for k in debt:
        debt[k] *= 1.0002
    owed = debt["union"] + debt["west"]
    service = min(0.04 * revenue, owed)
    if owed > 0:
        share = service / owed
        debt["union"] -= debt["union"] * share
        debt["west"] -= debt["west"] * share
    loan_in = state["loan_pool"] * 0.05
    state["loan_pool"] -= loan_in
    available = revenue - take - service + loan_in
    spend = {}
    for k, line in cfg["budget_lines"].items():
        spend[k] = state["shares"][k] * available
        target = clamp(spend[k] / (line["need"] * pop_total / 1e6), 0.0, 1.4)
        lv[k] = round(blend(lv[k], target, 0.08), 4)
    # slow progress: education raises technology
    state["tech"] = round(state["tech"] * (1 + 0.00004 * (lv["education"] - 0.6)), 6)

    # food: a slow average of the harvest feeds the city (grain is stored), a reserve buffers shortages
    fields = next(dd["id"] for dd in cfg["districts"] if dd["resource"] == "wheat")
    state["wheat_avg"] = round(state["wheat_avg"] + (ds[fields]["output"] - state["wheat_avg"]) / 240.0, 3)
    ratio = (state["wheat_avg"] / FOOD_NORM) * (0.88 + 0.12 * min(lv["subsidies"], 1.3)) / (pop_total / 600000.0)
    eff = ratio if state["reserve"] <= 0 else max(ratio, 0.95)
    if ratio >= 1:
        state["reserve"] = min(90.0, state["reserve"] + (ratio - 1) * 4)
    else:
        state["reserve"] = max(0.0, state["reserve"] - (1 - ratio) * 4)
    avg_level = sum(lv.values()) / len(lv)
    for dd in cfg["districts"]:
        d = ds[dd["id"]]
        d["hunger"] = round(blend(d["hunger"], clamp(0.1 + 1.5 * (1 - eff) + dd["hunger_bias"]), 0.08), 4)
        p = d["output"] / dd["base_output"]
        gap = 0.5 - 0.6 * (p - 0.85) + 0.5 * (take / max(revenue, 1e-9)) - 0.2 * (avg_level - 0.8)
        d["wage_gap"] = round(blend(d["wage_gap"], clamp(gap), 0.06), 4)

    base_ind = sum(dd["base_output"] for dd in cfg["districts"] if dd["resource"] in ("steel", "coal"))
    fulfil = (out["steel"] + out["coal"]) / base_ind / u["quota"]
    state["fulfil_hist"] = (state["fulfil_hist"] + [round(fulfil, 4)])[-30:]
    state["metrics"] = {"revenue": revenue, "take": take, "available": available,
                        "spend": spend, "out": out, "food_ratio": ratio}
