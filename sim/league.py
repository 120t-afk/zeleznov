"""A six-club football league, one club per district. Results follow the districts' condition."""
import demography
from util import EXTRA


def new_league(cfg):
    ids = [dd["id"] for dd in cfg["districts"]]
    return {"table": {i: {"p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "pts": 0} for i in ids},
            "round": 0, "season": 1, "last": [], "last_round": 0, "history": []}


def club(did):
    return EXTRA["clubs"][did]


def pairs(ids, rnd):
    n = len(ids)
    half = n - 1
    k, flip = rnd % half, (rnd % (2 * half)) >= half
    t = ids[:]
    for _ in range(k):
        t = [t[0]] + [t[-1]] + t[1:-1]
    out = [(t[i], t[n - 1 - i]) for i in range(n // 2)]
    return [(b, a) if flip else (a, b) for a, b in out]


def next_fixtures(state, cfg):
    ids = [dd["id"] for dd in cfg["districts"]]
    return pairs(ids, state["league"]["round"])


def strength(state, cfg, did):
    d = state["districts"][did]
    base = next(dd["base_output"] for dd in cfg["districts"] if dd["id"] == did)
    s = 1 + 0.35 * (0.5 - d["hunger"]) - 0.4 * d["strike"] + 0.3 * (d["output"] / base - 0.85)
    return max(0.6, min(1.4, s))


def standings(state):
    t = state["league"]["table"]
    rows = sorted(t.items(), key=lambda kv: (-kv[1]["pts"], -(kv[1]["gf"] - kv[1]["ga"]), -kv[1]["gf"], club(kv[0])))
    return [(i + 1, club(did), r) for i, (did, r) in enumerate(rows)]


def play(state, cfg, rng, add_event):
    L = state["league"]
    ids = [dd["id"] for dd in cfg["districts"]]
    results = []
    for h, a in pairs(ids, L["round"]):
        sh, sa = strength(state, cfg, h) * 1.1, strength(state, cfg, a)
        hg = demography.poisson(rng, 1.35 * (sh / sa) ** 0.8)
        ag = demography.poisson(rng, 1.05 * (sa / sh) ** 0.8)
        for did, gf, ga in ((h, hg, ag), (a, ag, hg)):
            r = L["table"][did]
            r["p"] += 1
            r["gf"] += gf
            r["ga"] += ga
            if gf > ga:
                r["w"] += 1
                r["pts"] += 2
            elif gf == ga:
                r["d"] += 1
                r["pts"] += 1
            else:
                r["l"] += 1
        results.append({"home": club(h), "away": club(a), "hg": hg, "ag": ag})
    L["last"] = results
    L["round"] += 1
    L["last_round"] = L["round"]
    if L["round"] >= 2 * (len(ids) - 1):
        champ = standings(state)[0][1]
        L["history"].append({"season": L["season"], "champion": champ})
        add_event("league_champion", 0.5, club=champ, season=L["season"])
        fresh = new_league(cfg)
        L["table"], L["round"] = fresh["table"], 0
        L["season"] += 1
