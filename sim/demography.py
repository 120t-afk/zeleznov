"""Births, deaths, ageing and migration (in both directions)."""
import math

from util import clamp

SHARES = [0.27, 0.35, 0.28, 0.10]  # ages 0-14, 15-39, 40-64, 65+
BAND_NAMES = ["0-14", "15-39", "40-64", "65+"]


def new_demo(total):
    return {"bands": [round(total * s, 1) for s in SHARES],
            "births": 0, "deaths": 0, "arrivals": 0, "departures": 0}


def poisson(rng, mu):
    if mu <= 0:
        return 0
    if mu > 30:
        return max(0, int(round(rng.gauss(mu, math.sqrt(mu)))))
    limit, k, p = math.exp(-mu), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def step(state, cfg, rng, add_event):
    ds, lv = state["districts"], state["levels"]
    demo = state["demo"]
    bands = demo["bands"]
    total = sum(d["pop"] for d in ds.values())
    mean = lambda k: sum(d[k] * d["pop"] for d in ds.values()) / total
    attract = 0.4 * (1 - mean("wage_gap")) + 0.3 * (1 - mean("hunger")) + 0.3 * (1 - mean("fear"))
    push = (0.55 + 0.1 * state["radio"]) - attract
    border = cfg["border"][state["border"]]
    emig_rate = 0.004 * (1 + 4 * max(0.0, push)) * border["exit"]
    immig_rate = 0.003 * (1 + 4 * max(0.0, -push)) * border["entry"]
    rates = cfg["death_rates"]
    band_rate = sum(s * r for s, r in zip(SHARES, rates))
    fertile = bands[1] / total
    births = deaths = departures = 0
    local = {}
    for dd in cfg["districts"]:
        d = ds[dd["id"]]
        fert = clamp(0.7 + 0.4 * (1 - d["hunger"]) + 0.2 * (d["trust"] - 0.5), 0.5, 1.3)
        b = poisson(rng, d["pop"] * 0.018 / 365 * fert * (fertile / 0.35))
        mort = (1.6 - 0.6 * min(lv["healthcare"], 1.3)) * (1 + 0.8 * d["hunger"])
        if state["epidemic"] > 0:
            mort *= 1.3
        dth = poisson(rng, d["pop"] * band_rate / 365 * mort)
        if dd["id"] == "coal":
            dth += state["extra_deaths"]
        e = poisson(rng, d["pop"] * emig_rate / 365 * (0.7 + 0.6 * d["hunger"] + 0.4 * d["rumour"]))
        local[dd["id"]] = (b, dth, e)
        births += b
        deaths += dth
        departures += e
    state["extra_deaths"] = 0
    arrivals = poisson(rng, total * immig_rate / 365)
    weights = {k: max(0.05, 1 - ds[k]["wage_gap"]) for k in ds}
    wsum = sum(weights.values())
    for did, (b, dth, e) in local.items():
        ds[did]["pop"] = max(1000.0, ds[did]["pop"] + b - dth - e + arrivals * weights[did] / wsum)
    # age structure
    for i, years in enumerate(cfg["age_band_years"][:3]):
        move = bands[i] / (years * 365)
        bands[i] -= move
        bands[i + 1] += move
    bands[0] += births
    weights_d = [s * r for s, r in zip(SHARES, rates)]
    wd = sum(weights_d)
    for i in range(4):
        bands[i] -= deaths * weights_d[i] / wd
    bands[1] -= departures * 0.6
    bands[2] -= departures * 0.4
    bands[0] += arrivals * 0.1
    bands[1] += arrivals * 0.6
    bands[2] += arrivals * 0.3
    new_total = sum(d["pop"] for d in ds.values())
    scale = new_total / sum(bands)
    demo["bands"] = [round(max(0.0, v * scale), 1) for v in bands]
    demo.update(births=births, deaths=deaths, arrivals=arrivals, departures=departures)
    if departures > 2.0 * total * 0.004 / 365:
        add_event("emigration_wave", 0.55 + min(departures / 60, 0.3), n=departures)
    if arrivals > 2.0 * total * 0.003 / 365:
        add_event("immigration_wave", 0.5, n=arrivals)
