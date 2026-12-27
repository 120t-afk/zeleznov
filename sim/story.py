"""Things that unfold over days: story arcs, Union inspections, delegations, rumours, topics, the chronicle."""
import names
from content import C, TOPIC_META, NEIGHBOURS, topic_ok
from events import add
from util import EXTRA, clamp, pick

ARC_STAGES = ["start", "middle", "turn", "end"]
INSPECT = [("announcement", 0), ("preparation", 3), ("arrival", 8), ("programme", 9), ("report", 12), ("consequences", 16)]
VISIT = ["arrival", "programme", "what they were shown", "farewell"]


def ensure(state):
    for key, value in (("arcs", []), ("arc_cool", {}), ("arc_today", None), ("inspection", None), ("inspection_today", None),
                       ("inspection_next", 0), ("delegation", None), ("delegation_today", None), ("rumours", []),
                       ("rumour_today", []), ("rumour_recent", []), ("topics_today", []), ("topic_recent", []), ("chronicle", [])):
        state.setdefault(key, value)


def district_name(cfg, did):
    return next(dd["name"] for dd in cfg["districts"] if dd["id"] == did)


# ---------------------------------------------------------------- story arcs

def step_arcs(state, cfg, rng):
    day = state["day"]
    state["arc_today"] = None
    for arc in list(state["arcs"]):
        if day >= arc["next"] and state["arc_today"] is None:
            if arc["stage"] >= 3:
                state["arcs"].remove(arc)
                state["arc_cool"][str(arc["cast"])] = day + 25
                continue
            arc["stage"] += 1
            arc["next"] = day + rng.randint(5, 9)
            state["arc_today"] = {"cast": arc["cast"], "arc": arc["arc"], "stage": ARC_STAGES[arc["stage"]]}
    if len(state["arcs"]) < 2 and state["arc_today"] is None and rng.random() < 0.07:
        busy = {a["cast"] for a in state["arcs"]}
        free = [i for i in range(len(state["cast"])) if i not in busy and state["arc_cool"].get(str(i), 0) <= day]
        if free:
            idx = pick(rng, free)
            lv = state["levels"]
            repression = clamp(lv["security"] / 1.3)
            weights = {"promotion": 1.0, "wedding": 1.0, "birth": 1.0, "illness": 0.6 + max(0.0, 1.3 - lv["healthcare"]),
                       "medal": 0.5, "disappearance": 0.15 + 1.5 * repression}
            arc = rng.choices(list(weights), weights=list(weights.values()))[0]
            state["arcs"].append({"cast": idx, "arc": arc, "stage": 0, "next": day + rng.randint(5, 9)})
            state["arc_today"] = {"cast": idx, "arc": arc, "stage": "start"}
            if arc == "disappearance":
                d = state["districts"][state["cast"][idx]["district"]]
                d["fear"] = clamp(d["fear"] + 0.02)
                d["rumour"] = clamp(d["rumour"] + 0.02)
    a = state["arc_today"]
    if a and a["arc"] == "medal" and a["stage"] == "end":
        d = state["districts"][state["cast"][a["cast"]]["district"]]
        d["party"] = clamp(d["party"] + 0.01)


# ---------------------------------------------------------------- Union inspection

def step_inspection(state, cfg, rng):
    day, u = state["day"], state["union"]
    state["inspection_today"] = None
    ins = state["inspection"]
    f = sum(state["fulfil_hist"]) / len(state["fulfil_hist"])
    if ins is None and day > 45 and day >= state["inspection_next"] and state["delegation"] is None:
        p = 0.004 + 0.012 * u["threat"] + 0.01 * max(0.0, 0.9 - f)
        if rng.random() < p:
            ins = state["inspection"] = {"start": day, "stage": -1, "did": pick(rng, [dd["id"] for dd in cfg["districts"]]),
                                         "name": names.person(rng), "report": None}
    if ins is not None:
        idx = max(i for i, (_, off) in enumerate(INSPECT) if off <= day - ins["start"])
        if idx > ins["stage"]:
            ins["stage"] = idx
            stage = INSPECT[idx][0]
            state["inspection_today"] = {"stage": stage, "did": ins["did"], "name": ins["name"], "report": ins["report"]}
            if stage == "report":
                if f >= 0.97 and u["defiance"] < 0.5:
                    kind = "praise"
                elif f >= 0.88:
                    kind = "warning"
                else:
                    kind = "threat"
                ins["report"] = kind
                state["inspection_today"]["report"] = kind
                if kind == "praise":
                    u["threat"] = clamp(u["threat"] - 0.05)
                elif kind == "warning":
                    u["threat"] = clamp(u["threat"] + 0.03)
                    u["influence"] = clamp(u["influence"] + 0.02)
                else:
                    u["threat"] = clamp(u["threat"] + 0.08)
                    u["influence"] = clamp(u["influence"] + 0.04)
                    u["advisers"] = min(10.0, u["advisers"] + 1)
                    state["debt"]["union"] += 40
            if stage == "consequences":
                state["inspection"] = None
                state["inspection_next"] = day + 90


# ---------------------------------------------------------------- delegations

def step_delegation(state, cfg, rng):
    day, u = state["day"], state["union"]
    state["delegation_today"] = None
    dl = state["delegation"]
    if dl is None and day > 30 and state["inspection"] is None and rng.random() < 0.012:
        hunger = sum(d["hunger"] for d in state["districts"].values()) / len(state["districts"])
        weights = {"Karpatia": 1.0, "Alpenland": 0.8, "Dravia": 1.0 if u["defiance"] >= 0.25 else 0.4,
                   "Westmark": 0.2 + 1.5 * max(0.0, u["defiance"] - 0.3) + 0.8 * hunger}
        who = rng.choices(list(weights), weights=list(weights.values()))[0]
        dl = state["delegation"] = {"who": who, "start": day, "stage": -1, "name": names.person(rng),
                                    "did": pick(rng, [dd["id"] for dd in cfg["districts"]])}
    if dl is not None:
        idx = min(3, day - dl["start"])
        if idx > dl["stage"]:
            dl["stage"] = idx
            state["delegation_today"] = {"who": dl["who"], "stage": VISIT[idx], "name": dl["name"], "did": dl["did"]}
            if idx == 3:
                nb = state["neighbours"]
                if dl["who"] == "Karpatia":
                    nb["karpatia"]["attitude"] = clamp(nb["karpatia"]["attitude"] + 0.05, -1, 1)
                elif dl["who"] == "Dravia":
                    u["trade_share"] = clamp(u["trade_share"] - 0.03)
                    u["threat"] = clamp(u["threat"] + 0.02)
                elif dl["who"] == "Alpenland":
                    u["trade_share"] = clamp(u["trade_share"] - 0.01)
                else:
                    state["radio"] = clamp(state["radio"] + 0.15)
                    u["threat"] = clamp(u["threat"] + 0.02)
                state["delegation"] = None


# ---------------------------------------------------------------- rumours

def step_rumours(state, cfg, rng):
    day = state["day"]
    ds = state["districts"]
    ids = [dd["id"] for dd in cfg["districts"]]
    state["rumour_today"] = []
    for r in list(state["rumours"]):
        age = day - r["start"]
        for did in r["districts"]:
            ds[did]["rumour"] = clamp(ds[did]["rumour"] + 0.004)
        if age == 1 and len(r["districts"]) == 1:
            other = pick(rng, [i for i in ids if i not in r["districts"]])
            r["districts"].append(other)
            state["rumour_today"].append({"topic": r["topic"], "kind": "spread", "did": other, "name": r["name"], "from": r["districts"][0]})
        if age >= r["len"]:
            kind = "true" if r["true"] else "false"
            state["rumour_today"].append({"topic": r["topic"], "kind": kind, "did": r["districts"][0], "name": r["name"], "from": r["districts"][0]})
            for did in r["districts"]:
                if r["true"]:
                    ds[did]["trust"] = clamp(ds[did]["trust"] - 0.01)
                    ds[did]["rumour"] = clamp(ds[did]["rumour"] + 0.02)
                else:
                    ds[did]["rumour"] = clamp(ds[did]["rumour"] - 0.03)
            state["rumours"].remove(r)
    mean_rumour = sum(d["rumour"] for d in ds.values()) / len(ds)
    if len(state["rumours"]) < 2 and rng.random() < 0.05 + 0.15 * mean_rumour:
        recent = {t for d, t in state["rumour_recent"] if day - d < 25}
        pool = [t for t in C["rumours"] if t not in recent]
        if pool:
            topic = pick(rng, pool)
            did = pick(rng, ids)
            state["rumours"].append({"topic": topic, "start": day, "districts": [did], "name": names.person(rng),
                                     "true": rng.random() < 0.45, "len": rng.randint(3, 6)})
            state["rumour_recent"] = (state["rumour_recent"] + [[day, topic]])[-40:]
            state["rumour_today"].append({"topic": topic, "kind": "start", "did": did, "name": state["rumours"][-1]["name"], "from": did})


# ---------------------------------------------------------------- topics and the chronicle

def pick_topics(state, cfg, rng, date):
    day = state["day"]
    pool = [t for t in C["topics"] if topic_ok(t, date.month)]
    recent = {t for d, t in state["topic_recent"] if day - d < 8}
    free = [t for t in pool if t not in recent] or pool
    chosen = rng.sample(free, min(3, len(free)))
    state["topics_today"] = chosen
    state["topic_recent"] = (state["topic_recent"] + [[day, t] for t in chosen])[-60:]


def chronicle(state, cfg, date):
    ch = state["chronicle"]
    iso = date.isoformat()
    for ev in state["events"]:
        if ev["importance"] >= 0.6 and not (ev["kind"] == "plan_result" and 90 <= ev["params"]["pct"] <= 105):
            ch.append({"day": state["day"], "date": iso, "kind": ev["kind"], "params": ev["params"]})
    it = state["inspection_today"]
    if it and it["stage"] in ("announcement", "report"):
        text = ("A Union inspection commission was announced." if it["stage"] == "announcement"
                else f"The Union commission's report was a {it['report']}.")
        ch.append({"day": state["day"], "date": iso, "text": text})
    dt = state["delegation_today"]
    if dt and dt["stage"] == "arrival":
        ch.append({"day": state["day"], "date": iso, "text": f"A delegation from {dt['who']} arrived."})
    del ch[:-600]


def step(state, cfg, rng, date):
    ensure(state)
    step_arcs(state, cfg, rng)
    step_inspection(state, cfg, rng)
    step_delegation(state, cfg, rng)
    step_rumours(state, cfg, rng)
    pick_topics(state, cfg, rng, date)
    chronicle(state, cfg, date)
