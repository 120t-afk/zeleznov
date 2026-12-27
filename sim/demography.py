"""Births, deaths, ageing, famine and migration, tracked by single year of age.

People are kept as two lists (men and women), one entry for each age from 0 to
95 (the last entry means 95 and over). Every day a small share of each age moves
to the next one, so the age tree changes slowly and smoothly.

Tune BIRTH_TARGET to change how many babies are born (0.0182 means about 18 per
1 000 people a year, roughly 30 a day for 600 000 people, as in the 1950s).
"""
import math

from util import clamp

AGES = 96
BAND_LABELS = ["0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39", "40-44",
               "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80+"]
# share of the people in each 5-year band in 1950 (percent), with a dent from the war years
SHARES = [9.8, 7.4, 7.8, 9.0, 8.8, 8.2, 7.6, 7.0, 6.6, 6.2, 5.4, 4.6, 3.8, 3.0, 4.8]
MALE = [0.512, 0.512, 0.512, 0.505, 0.49, 0.47, 0.46, 0.46, 0.47, 0.47, 0.46, 0.45, 0.44, 0.43, 0.40]
BIRTH_TARGET = 0.0182                  # births per person per year at the start
MEN_RISK, WOMEN_RISK = 1.12, 0.90
DEATH_BAND = [0.014, 0.002, 0.0015, 0.002, 0.0025, 0.003, 0.0035, 0.0045, 0.006, 0.009, 0.014, 0.022, 0.034, 0.054]
FERTILITY = {15: .02, 16: .04, 17: .06, 18: .09, 19: .12, 20: .15, 21: .16, 22: .17, 23: .17, 24: .165, 25: .16,
             26: .15, 27: .14, 28: .13, 29: .12, 30: .11, 31: .10, 32: .09, 33: .08, 34: .07, 35: .06, 36: .05,
             37: .045, 38: .04, 39: .03, 40: .025, 41: .02, 42: .015, 43: .01, 44: .005}
MOVERS = [0.04, 0.04, 0.04, 0.09, 0.12, 0.12, 0.11, 0.10, 0.08, 0.06, 0.05, 0.04, 0.03, 0.02, 0.01]
FAMINE_RATE = 0.03                     # extra yearly death risk at the worst hunger
LAG_DAYS = 270                         # births react to hunger nine months later


def _death_rate(age):
    if age == 0:
        return 0.040
    if age < 5:
        return 0.005
    if age < 70:
        return 0.56 * DEATH_BAND[age // 5]
    return 0.56 * min(0.60, 0.075 * 1.085 ** (age - 70))


def _famine_weight(age):
    return 4.0 if age < 5 else 1.5 if age < 15 else 0.8 if age < 65 else 3.0


DEATH = [_death_rate(a) for a in range(AGES)]
VULN = [_famine_weight(a) for a in range(AGES)]
MOVE_W = [MOVERS[min(a // 5, 14)] for a in range(AGES)]


def new_demo(total):
    weights = [0.86 ** k for k in range(26)]
    wsum = sum(weights)
    m, f = [], []
    for a in range(AGES):
        if a < 70:
            share = SHARES[a // 5] / 5
            male = MALE[a // 5]
        else:
            share = SHARES[14] * weights[a - 70] / wsum
            male = max(0.28, 0.40 - 0.005 * (a - 70))
        m.append(round(total * share / 100 * male, 1))
        f.append(round(total * share / 100 * (1 - male), 1))
    return {"m": m, "f": f, "births": 0, "deaths": 0, "arrivals": 0, "departures": 0, "famine": 0, "hl": []}


def _fertile(f):
    return sum(f[a] * FERTILITY[a] for a in range(15, 45))


_START = new_demo(600000)
BIRTH_SCALE = BIRTH_TARGET * 600000 / _fertile(_START["f"])


def rebuild(state):
    """Give an older city (or one with 5-year bands) the single-year structure, keeping its population."""
    total = sum(d["pop"] for d in state["districts"].values())
    old = state.get("demo", {})
    fresh = new_demo(total)
    for key in ("births", "deaths", "arrivals", "departures"):
        fresh[key] = old.get(key, 0)
    state["demo"] = fresh


def band_counts(demo):
    """(label, men, women) for 0-4 ... 75-79 and 80+."""
    rows = []
    for i in range(16):
        rows.append((BAND_LABELS[i], sum(demo["m"][5 * i:5 * i + 5]), sum(demo["f"][5 * i:5 * i + 5])))
    rows.append(("80+", sum(demo["m"][80:]), sum(demo["f"][80:])))
    return rows


def four_bands(demo):
    both = [a + b for a, b in zip(demo["m"], demo["f"])]
    return [sum(both[0:15]), sum(both[15:40]), sum(both[40:65]), sum(both[65:])]


def over80(demo):
    return sum(demo["m"][80:]) + sum(demo["f"][80:])


def median_age(demo):
    both = [a + b for a, b in zip(demo["m"], demo["f"])]
    half, acc = sum(both) / 2, 0.0
    for age, v in enumerate(both):
        if acc + v >= half:
            return age + (half - acc) / max(v, 1e-9)
        acc += v
    return 0.0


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
    m, f = demo["m"], demo["f"]
    total = sum(d["pop"] for d in ds.values())
    mean = lambda k: sum(d[k] * d["pop"] for d in ds.values()) / total
    hunger = mean("hunger")
    lag = demo.setdefault("hl", [])
    lag.append(round(hunger, 4))
    del lag[:-(LAG_DAYS + 1)]
    h_then = lag[0] if len(lag) > LAG_DAYS else hunger          # hunger nine months ago
    attract = 0.4 * (1 - mean("wage_gap")) + 0.3 * (1 - hunger) + 0.3 * (1 - mean("fear"))
    push = (0.55 + 0.1 * state["radio"]) - attract
    border = cfg["border"][state["border"]]
    emig_rate = 0.004 * (1 + 4 * max(0.0, push)) * border["exit"]
    immig_rate = 0.003 * (1 + 4 * max(0.0, -push)) * border["entry"]
    people = sum(m) + sum(f)

    fert = clamp(0.75 + 0.35 * (1 - h_then) + 0.2 * (mean("trust") - 0.5), 0.45, 1.3)
    births_exp = _fertile(f) * BIRTH_SCALE / 365 * fert
    deadly_m = [a * r * MEN_RISK for a, r in zip(m, DEATH)]
    deadly_f = [a * r * WOMEN_RISK for a, r in zip(f, DEATH)]
    deaths_exp = (sum(deadly_m) + sum(deadly_f)) / 365
    s = clamp((hunger - 0.30) / 0.60)                            # how bad the famine is, 0 to 1
    famine_m = [a * FAMINE_RATE * s * v / 365 for a, v in zip(m, VULN)]
    famine_f = [a * FAMINE_RATE * s * v / 365 for a, v in zip(f, VULN)]
    famine_exp = sum(famine_m) + sum(famine_f)

    births = deaths = departures = 0
    local = {}
    for dd in cfg["districts"]:
        d = ds[dd["id"]]
        share = d["pop"] / total
        b = poisson(rng, births_exp * share)
        mort = (1.6 - 0.6 * min(lv["healthcare"], 1.3)) * (1 + 0.8 * d["hunger"])
        if state["epidemic"] > 0:
            mort *= 1.3
        dth = poisson(rng, deaths_exp * share * mort)
        if dd["id"] == "coal":
            dth += state["extra_deaths"]
        e = poisson(rng, d["pop"] * emig_rate / 365 * (0.7 + 0.6 * d["hunger"] + 0.4 * d["rumour"]))
        local[dd["id"]] = (b, dth, e)
        births += b
        deaths += dth
        departures += e
    famine = poisson(rng, famine_exp)
    deaths += famine
    state["extra_deaths"] = 0
    arrivals = poisson(rng, total * immig_rate / 365)
    weights = {k: max(0.05, 1 - ds[k]["wage_gap"]) for k in ds}
    wsum = sum(weights.values())
    for did, (b, dth, e) in local.items():
        ds[did]["pop"] = max(1000.0, ds[did]["pop"] + b - dth - famine * ds[did]["pop"] / total - e
                             + arrivals * weights[did] / wsum)

    # ageing: a small share of every age moves up each day
    for arr in (m, f):
        moves = [arr[a] / 365 for a in range(AGES - 1)]
        for a in range(AGES - 1):
            arr[a] -= moves[a]
            arr[a + 1] += moves[a]
    m[0] += births * 0.512
    f[0] += births * 0.488
    # ordinary deaths and famine deaths, by age and sex
    tot_w = (sum(deadly_m) + sum(deadly_f)) or 1.0
    ordinary = deaths - famine
    for a in range(AGES):
        m[a] -= ordinary * deadly_m[a] / tot_w
        f[a] -= ordinary * deadly_f[a] / tot_w
    if famine_exp > 0:
        for a in range(AGES):
            m[a] -= famine * famine_m[a] / famine_exp
            f[a] -= famine * famine_f[a] / famine_exp
    # migration, mostly young adults
    out_w = [(x + y) * w for x, y, w in zip(m, f, MOVE_W)]
    s_out = sum(out_w) or 1.0
    in_w = sum(MOVE_W)
    for a in range(AGES):
        share = departures * out_w[a] / s_out
        pm = m[a] / max(m[a] + f[a], 1e-9)
        m[a] -= share * pm
        f[a] -= share * (1 - pm)
        inflow = arrivals * MOVE_W[a] / in_w
        m[a] += inflow * 0.55
        f[a] += inflow * 0.45
    new_total = sum(d["pop"] for d in ds.values())
    scale = new_total / max(sum(m) + sum(f), 1e-9)
    demo["m"] = [round(max(0.0, v * scale), 1) for v in m]
    demo["f"] = [round(max(0.0, v * scale), 1) for v in f]
    demo.update(births=births, deaths=deaths, arrivals=arrivals, departures=departures, famine=famine)
    if departures > 2.0 * total * 0.004 / 365:
        add_event("emigration_wave", 0.55 + min(departures / 60, 0.3), n=departures)
    if arrivals > 2.0 * total * 0.003 / 365:
        add_event("immigration_wave", 0.5, n=arrivals)
    if famine >= 12 and state["day"] - demo.get("famine_event", -99) >= 5:
        demo["famine_event"] = state["day"]
        add_event("famine_deaths", 0.92, n=famine)
