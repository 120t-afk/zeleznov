"""Society's mood, the Union, elections, regime label, autonomy and the lies."""
import random

from events import add
from economy import default_shares
from util import clamp, blend


def apply_profile(state, cfg, key):
    prof = cfg["profiles"][key]
    shares = default_shares(cfg)
    for line, mult in prof["shift"].items():
        shares[line] *= mult
    total = sum(shares.values())
    state["shares"] = {k: v / total for k, v in shares.items()}
    state["profile"] = key
    state["union"]["target_defiance"] = prof["defiance"]
    border = prof["border"]
    if state["union"]["threat"] >= 0.85 and border == "open":
        border = "managed"
    state["border"] = border


def step_society(state, cfg):
    lv, u, ds = state["levels"], state["union"], state["districts"]
    sec = clamp(lv["security"] / 1.3)
    prop = clamp(lv["propaganda"] / 1.3)
    health = min(lv["healthcare"], 1.2) / 1.2
    edu = min(lv["education"], 1.2) / 1.2
    gap = clamp(state["truth_gap"] / 60)
    m = state["metrics"]
    take_rate = m["take"] / max(m["revenue"], 1e-9)
    total = sum(d["pop"] for d in ds.values())
    approval = 0.0
    for d in ds.values():
        fear_t = 0.12 + 0.5 * sec + 0.15 * u["threat"] + (0.1 if d["strike"] > 0.2 else 0.0)
        d["fear"] = blend(d["fear"], clamp(fear_t), 0.05)
        d["party"] = blend(d["party"], clamp(0.35 + 0.35 * prop + 0.2 * (1 - d["hunger"]) - 0.25 * d["rumour"]), 0.05)
        d["union"] = blend(d["union"], clamp(0.6 - 0.5 * u["defiance"] + 0.2 * prop - 0.8 * take_rate), 0.05)
        d["national"] = blend(d["national"], clamp(0.25 + 0.4 * (1 - state["autonomy"] / 100) + 0.2 * u["defiance"]), 0.05)
        d["trust"] = blend(d["trust"], clamp(0.15 + 0.3 * (1 - d["hunger"]) + 0.15 * health + 0.1 * d["support"] - 0.25 * d["wage_gap"] - 0.3 * gap * edu), 0.05)
        d["rumour"] = blend(d["rumour"], clamp(0.15 + 0.4 * (1 - d["trust"]) * (1 - 0.6 * d["fear"]) + 0.25 * state["radio"]
                                               + 0.1 * (d["whisperers"] - d["informers"] * sec)), 0.05)
        approval += d["support"] * d["pop"]
        for k in ("hunger", "wage_gap", "fear", "party", "union", "national", "trust", "rumour", "strike"):
            d[k] = round(d[k], 4)
    state["approval"] = round(approval / total, 4)


def step_union(state, cfg):
    u = state["union"]
    u["defiance"] = round(blend(u["defiance"], u["target_defiance"], 0.05), 4)
    f = sum(state["fulfil_hist"]) / len(state["fulfil_hist"])
    u["threat"] = clamp(u["threat"] + 0.006 * max(0.0, u["defiance"] - 0.3) + 0.008 * max(0.0, 0.85 - f)
                        - 0.003 * max(0.0, 0.3 - u["defiance"]) - 0.0015)
    rev = max(state["metrics"]["revenue"], 1e-9)
    d = state["debt"]
    load = clamp((d["union"] + 0.5 * d["west"]) / (rev * 60))
    target = clamp(0.85 - 0.6 * u["defiance"] + 0.3 * load + 0.2 * u["threat"])
    u["influence"] = blend(u["influence"], target, 0.01)
    u["advisers"] = blend(u["advisers"], 3 + 7 * u["threat"], 0.02)
    u["trade_share"] = clamp(blend(u["trade_share"], 0.85 - 0.5 * u["defiance"], 0.01))
    for k in ("threat", "influence", "advisers", "trade_share"):
        u[k] = round(u[k], 4)


def autonomy(state):
    u, d = state["union"], state["debt"]
    rev = max(state["metrics"]["revenue"], 1e-9)
    load = clamp((d["union"] + 0.5 * d["west"]) / (rev * 60))
    return clamp(100 - 40 * u["influence"] - 20 * load - 20 * u["trade_share"] - 20 * clamp(u["advisers"] / 10), 0, 100)


def lie_factors(state, cfg):
    """Official figure = real figure x factor. Same result all day, so both papers agree."""
    rng = random.Random(f"lie-{cfg['seed']}-{state['day']}")
    ls = state["lie_strength"]
    return {k: 1 + b * ls * (0.85 + 0.3 * rng.random()) for k, b in cfg["lie_bias"].items()}


def plan_period(state, cfg, rng):
    u = state["union"]
    f = sum(state["fulfil_hist"]) / len(state["fulfil_hist"])
    pct = round(f * 100)
    official = round(min(150, pct * (1 + 0.25 * state["lie_strength"])))
    add(state, "plan_result", 0.75, pct=pct, official_pct=official)
    if f < 0.9:
        u["threat"] = clamp(u["threat"] + 0.06)
        u["influence"] = clamp(u["influence"] + 0.03)
        state["debt"]["union"] += 40
        add(state, "union_pressure", 0.7, what="a fraternal credit and more advisers")
    elif f > 1.0:
        u["threat"] = clamp(u["threat"] - 0.05)
    u["quota"] = round(u["quota"] * 1.005, 4)
    elect(state, cfg, rng)


def elect(state, cfg, rng):
    ds, u = state["districts"], state["union"]
    votes = {"hardliner": 0.0, "technocrat": 0.0, "reformer": 0.0}
    best = {k: (-9, None) for k in votes}
    total = sum(d["pop"] for d in ds.values())
    for dd in cfg["districts"]:
        d = ds[dd["id"]]
        score = {
            "hardliner": 0.5 * (d["fear"] - 0.4) + 0.4 * (d["party"] - 0.6) + 0.3 * (d["union"] - 0.5)
                         - 0.3 * (d["hunger"] - 0.2) + 0.15 * (u["influence"] - 0.8),
            "technocrat": 0.1 + 0.3 * (d["trust"] - 0.55) - 0.3 * d["strike"],
            "reformer": 0.4 * (d["hunger"] - 0.2) + 0.3 * (0.5 - d["union"]) + 0.3 * (d["national"] - 0.3)
                        + 0.2 * (d["rumour"] - 0.2) - 0.4 * (d["fear"] - 0.4) - 0.1 * (u["influence"] - 0.8),
        }
        score[state["profile"]] -= 0.07 * state["ruled"]  # fatigue with those in power
        score = {k: v + rng.gauss(0, 0.08) for k, v in score.items()}
        win = max(score, key=score.get)
        votes[win] += d["pop"]
        for k, v in score.items():
            if v > best[k][0]:
                best[k] = (v, dd)
    winner = max(votes, key=votes.get)
    state["ruled"] = state["ruled"] + 1 if winner == state["profile"] else 0
    state["seat"] = best[winner][1]["id"]
    apply_profile(state, cfg, winner)
    add(state, "election", 0.65, winner=cfg["profiles"][winner]["label"].lower(),
        seat=best[winner][1]["name"], votes=round(100 * votes[winner] / total))


def update_regime(state, cfg):
    lv, u, ds = state["levels"], state["union"], state["districts"]
    sec = clamp(lv["security"] / 1.3)
    prop = clamp(lv["propaganda"] / 1.3)
    mean_fear = sum(d["fear"] for d in ds.values()) / len(ds)
    mean_strike = sum(d["strike"] for d in ds.values()) / len(ds)
    repression = 0.5 * sec + 0.5 * mean_fear
    state["lie_strength"] = round(clamp(0.25 + 0.45 * prop + 0.3 * repression, 0.1, 1.0), 4)
    state["autonomy"] = round(autonomy(state), 2)
    f = lie_factors(state, cfg)
    state["truth_gap"] = round(100 * sum(abs(v - 1) for v in f.values()) / len(f), 2)
    if mean_strike > 0.35:
        label = "Unrest"
    elif state["autonomy"] >= 75 and u["defiance"] >= 0.7 and u["threat"] > 0.6:
        label = "Open break"
    elif repression > 0.65:
        label = "Hardline crackdown"
    elif u["defiance"] >= 0.4 and repression < 0.4:
        label = "Reform communism"
    elif state["autonomy"] >= 45:
        label = "Managed autonomy"
    else:
        label = "Loyal satellite"
    if label != state["regime"]:
        add(state, "regime_change", 0.7, label=label, old=state["regime"])
        state["regime"] = label


def step(state, cfg, rng):
    step_society(state, cfg)
    step_union(state, cfg)
    if state["day"] % cfg["plan_period_days"] == 0:
        plan_period(state, cfg, rng)
    update_regime(state, cfg)
