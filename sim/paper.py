"""Builds the two newspapers from the simulation state and the phrase library.

Every sentence comes from a template filled with facts of the day, so the paper
never says anything the simulation did not do. Texts live in data/phrases.json
and data/phrases_plus.json; the second one is merged into the first.
"""
import html
import json
import pathlib
import random
import re

import league
import names
from demography import BAND_NAMES
from events import top
from politics import lie_factors
from util import EXTRA, clamp, fictional_date, long_date, num, pick

_DATA = pathlib.Path(__file__).parent / "data"


def _merge(base, plus):
    for key, value in plus.items():
        if key not in base:
            base[key] = value
        elif isinstance(value, dict) and isinstance(base[key], dict):
            _merge(base[key], value)
        elif isinstance(value, list) and isinstance(base[key], list):
            base[key].extend(x for x in value if x not in base[key])
    return base


PHRASES = _merge(json.loads((_DATA / "phrases.json").read_text(encoding="utf-8")),
                 json.loads((_DATA / "phrases_plus.json").read_text(encoding="utf-8")))
FOREIGN = {"union_pressure", "trade_deal", "loan_offer", "radio_campaign", "border_incident", "delegation"}
LEDGER = [  # key, label, how to format
    ("population", "Population", "int"), ("births", "Births per 1 000 a year", "dec"),
    ("deaths", "Deaths per 1 000 a year", "dec"), ("steel", "Steel this month, thousand tons", "int"),
    ("coal", "Coal this month, thousand tons", "int"), ("grain", "Grain reserve, days", "int"),
    ("health", "Clinics, million crowns a month", "int"), ("education", "Schools, million crowns a month", "int"),
    ("defence", "Defence, percent of the budget", "dec"), ("budget", "Whole budget, million crowns a month", "int"),
]


class Safe(dict):
    def __missing__(self, key):
        return "..."


def esc(text):
    return html.escape(text, quote=False)


def fill(template, params):
    text = esc(template.format_map(Safe(params)))
    # "In The Coal Basin" -> "In the Coal Basin" in the middle of a sentence
    return re.sub(r"(?<=[A-Za-z,:] )The (Steelworks|Coal Basin|Collective Fields)", r"the \1", text)


def spark(values, w=280, h=46):
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{2 + i * (w - 4) / (len(values) - 1):.1f},{h - 4 - (v - lo) / span * (h - 8):.1f}"
                   for i, v in enumerate(values))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" role="img" aria-label="trend">'
            f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>')


def table(head, rows, css=""):
    th = "".join(f"<th>{esc(c)}</th>" for c in head)
    tr = "".join("<tr>" + "".join(f"<td>{esc(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{css}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def box(title, inner, css=""):
    return f'<section class="box {css}"><h3>{esc(title)}</h3>{inner}</section>'


# ---------------------------------------------------------------- numbers

def measured(state):
    h = state["history"][-30:]
    n = len(h)
    pop = h[-1]["pop"]
    sp = state["metrics"]["spend"]
    return {
        "population": pop,
        "births": sum(x["births"] for x in h) / n * 365 / pop * 1000,
        "deaths": sum(x["deaths"] for x in h) / n * 365 / pop * 1000,
        "steel": sum(x["steel"] for x in h) / n * 12,
        "coal": sum(x["coal"] for x in h) / n * 30,
        "grain": state["reserve"],
        "health": sp["healthcare"] * 30, "education": sp["education"] * 30,
        "defence": state["shares"]["defence"] * 100,
        "budget": sum(sp.values()) * 30,
        "arrivals": state["demo"]["arrivals"], "departures": state["demo"]["departures"],
    }


def show(value, how):
    return num(value) if how == "int" else f"{value:.1f}"


def ledger_rows(state, cfg):
    real, f = measured(state), lie_factors(state, cfg)
    return [(label, show(real[k] * f[k], how), show(real[k], how)) for k, label, how in LEDGER]


def district_mood(d):
    sat = 1 - (0.4 * d["hunger"] + 0.3 * d["wage_gap"] + 0.1 * d["fear"] + 0.2 * (1 - d["trust"]))
    return clamp((sat - 0.45) / 0.45)


def city_mood(state):
    ds = state["districts"]
    total = sum(d["pop"] for d in ds.values())
    return sum(district_mood(d) * d["pop"] for d in ds.values()) / total


def official_mood(state):
    return min(99, round(100 * city_mood(state) * (1 + 0.9 * state["lie_strength"])))


# ---------------------------------------------------------------- boxes

def demography_box(state, cfg, official):
    d, f = state["demo"], lie_factors(state, cfg)
    real = measured(state)
    k = (lambda key, v: round(v * f[key])) if official else (lambda key, v: v)
    births, deaths = k("births", d["births"]), k("deaths", d["deaths"])
    arrivals, departures = k("arrivals", d["arrivals"]), k("departures", d["departures"])
    pop = real["population"] * (f["population"] if official else 1)
    net = births - deaths + arrivals - departures
    rows = [("Born", births), ("Died", deaths),
            ("Welcomed" if official else "Arrived", arrivals),
            ("Travelled abroad" if official else "Left", departures),
            ("Net change", f"{'+' if net >= 0 else '-'}{abs(net)}"), ("Population", num(pop))]
    chart = "" if official else spark([x["pop"] for x in state["history"][-30:]])
    return box("Population today", table(["", "Persons"], rows) + chart)


def age_box(state, official):
    bands = state["demo"]["bands"]
    total = sum(bands)
    rows = [(BAND_NAMES[i], num(b), f"{100 * b / total:.1f}%") for i, b in enumerate(bands)]
    dep = (bands[0] + bands[3]) / max(bands[1] + bands[2], 1)
    note = (f"Children under 15 are {100 * bands[0] / total:.0f} percent of the people: a young, growing nation."
            if official else f"There are {dep:.2f} children and pensioners for every person of working age.")
    return box("The people grow" if official else "Age of the people, this week",
               table(["Age", "Persons", "Share"], rows) + f"<p>{esc(note)}</p>")


def loyalty_box(state, cfg, official):
    boost = 1 + 0.5 * state["lie_strength"] if official else 1.0
    rows = []
    for dd in cfg["districts"]:
        d = state["districts"][dd["id"]]
        rows.append((dd["name"], f'{min(99, 100 * d["party"] * boost):.0f}%', f'{min(99, 100 * d["union"] * boost):.0f}%'))
    return box("The people and the Party" if official else "Loyalty barometer, counted",
               table(["District", "Loyal to the Party", "Loyal to the Union"], rows))


def weather_key(w):
    t, r = w["temp"], w["rain"]
    if t < 1 and r > 1.15:
        return "snow"
    if t < -2:
        return "clearfrost" if r < 0.9 else "frost"
    if r > 1.5:
        return "storm"
    if t > 26:
        return "hot"
    if r > 1.3:
        return "wet"
    if r < 0.8:
        return "dry"
    if t < 3:
        return "cold"
    return "mixed"


def short_date(cfg, day):
    d = fictional_date(cfg, day)
    return f"{d.day} {d:%B} {d.year}"


def weather_box(state, cfg):
    w = state["weather"]
    text = f'{PHRASES["weather"][weather_key(w)]} Mean temperature {w["temp"]:.0f} degrees; rain {w.get("mm", 0):.0f} mm.'
    rec = state.get("records", {})
    if state["day"] > 60 and "tmin" in rec and "tmax" in rec:
        text += (f' Coldest day so far: {rec["tmin"][0]:.0f} degrees ({short_date(cfg, rec["tmin"][1])}); '
                 f'warmest: {rec["tmax"][0]:.0f} degrees ({short_date(cfg, rec["tmax"][1])}).')
    return box("Weather and harvest outlook", f"<p>{esc(text)}</p>")


def market_box(state, cfg):
    cur_names, labels = EXTRA["currency_names"], EXTRA["resource_labels"]
    rows = []
    for cur in sorted({s["currency"] for s in cfg["resources"].values()}):
        res = [r for r, s in cfg["resources"].items() if s["currency"] == cur]
        base = cfg["resources"][res[0]]["base_rate"]
        hist = state.get("rate_hist", {}).get(cur, [])
        now = hist[-1] if hist else state["rates"].get(cur, base)
        past = hist[-31] if len(hist) > 30 else (hist[0] if hist else now)
        index = state["price_index"][res[0]]
        rows.append((f"{cur} ({cur_names.get(cur, '')})", ", ".join(labels.get(r, r) for r in res), f"{base:g}", f"{now:.4g}",
                     f"{(now / base - 1) * 100:+.1f}%", f"{(now / past - 1) * 100:+.1f}%", f"{index:.2f}"))
    source = "live from the European Central Bank" if state.get("rates_live") else "last known rates"
    note = (f"Units of each currency per euro, {source}. The index is today's rate divided by the base rate, "
            "limited to between 0.80 and 1.25, and it multiplies the city's price for that product.")
    return box("The exchange board",
               table(["Currency", "Sets the price of", "Base", "Today", "Since base", "30 days", "Index"], rows, "figures")
               + f'<p class="note">{esc(note)}</p>')


def mood_box(state, cfg, official, rng):
    ph = PHRASES
    if official:
        text = fill(pick(rng, ph["mood_official"]), {"pct": official_mood(state)})
        return box("The mood of the people", f"<p>{text}</p>")
    ds = state["districts"]
    rows = []
    for dd in cfg["districts"]:
        d = ds[dd["id"]]
        if d["hunger"] > 0.35:
            topic = "bread"
        elif d["rumour"] > 0.35:
            topic = "radio" if state["radio"] > 0.15 else "rumour"
        elif d["strike"] > 0.15:
            topic = "strike"
        elif d["fear"] > 0.55:
            topic = "informers"
        elif dd["id"] == "rail" and state["demo"]["departures"] > 10:
            topic = "departures"
        else:
            topic = pick(rng, ["football", "prices", "weather"])
        rows.append((dd["name"], f"{100 * district_mood(d):.0f}%", f"{100 * d['rumour']:.0f}%", pick(rng, ph["topics"][topic])))
    head = fill(pick(rng, ph["mood_truth"]), {"pct": round(100 * city_mood(state)), "official": official_mood(state)})
    return box("Mood report, counted", f"<p>{head}</p>" + table(["District", "Mood", "Rumour", "Talking about"], rows))


def citizen(state, cfg):
    rng = random.Random(f"citizen-{cfg['seed']}-{state['day']}")
    cast = state.get("cast", [])
    if cast and rng.random() < 0.6:
        c = cast[state["day"] % len(cast)]
        return {"name": c["name"], "job": c["job"], "did": c["district"], "cast": True}, rng
    did = pick(rng, [dd["id"] for dd in cfg["districts"]])
    return {"name": names.person(rng), "job": pick(rng, EXTRA["jobs"][did]), "did": did, "cast": False}, rng


def citizen_box(state, cfg, kind):
    c, rng = citizen(state, cfg)
    d = state["districts"][c["did"]]
    dname = next(dd["name"] for dd in cfg["districts"] if dd["id"] == c["did"])
    params = {"name": c["name"], "job": c["job"], "district": dname, "n": rng.randint(3, 40),
              "hours": f"{0.2 + 5.5 * d['hunger']:.1f}"}
    if kind == "morning":
        pool = PHRASES["citizen_morning_cast"] if c["cast"] and rng.random() < 0.5 else PHRASES["citizen_morning"]
        title = "Citizen of the day"
    else:
        mood = ("hungry" if d["hunger"] > 0.35 else "afraid" if d["fear"] > 0.6
                else "hopeful" if d["trust"] > 0.55 and d["hunger"] < 0.25 else "tired")
        pool = PHRASES["citizen_evening"][mood]
        title = "The same citizen, in truth"
    return box(title, f"<p>{fill(pick(rng, pool), params)}</p>", "citizen")


def league_box(state, cfg, date):
    L = state.get("league")
    if not L:
        return ""
    wd = date.weekday()
    rows = [(pos, club, r["p"], r["w"], r["d"], r["l"], f'{r["gf"]}:{r["ga"]}', r["pts"]) for pos, club, r in league.standings(state)]
    tab = table(["#", "Club", "P", "W", "D", "L", "Goals", "Pts"], rows, "league")
    if wd == 6 and L["last"]:
        res = "".join(f"<li>{esc(m['home'])} {m['hg']}:{m['ag']} {esc(m['away'])}</li>" for m in L["last"])
        return box(f"Football, round {L['last_round']}, season {L['season']}", f'<ul class="list">{res}</ul>{tab}')
    if wd == 5:
        fx = "".join(f"<li>{esc(league.club(h))} v {esc(league.club(a))}</li>" for h, a in league.next_fixtures(state, cfg))
        return box(f"Football today, round {L['round'] + 1}", f'<ul class="list">{fx}</ul>')
    if L["last"]:
        top1 = league.standings(state)[0]
        m = L["last"][0]
        line = (f"Last round: {m['home']} {m['hg']}:{m['ag']} {m['away']}. "
                f"{top1[1]} lead the table with {top1[2]['pts']} points after {top1[2]['p']} matches.")
        return box("Football", f"<p>{esc(line)}</p>")
    return ""


def culture_box(state, cfg, kind, rng):
    c = state.get("culture")
    if not c:
        return ""
    banned = state["profile"] == "hardliner"
    if kind == "morning":
        films = [f for f in c["films"] if not (f["origin"] == "westmark" and banned)]
        times = ["16:00", "18:30", "19:00", "20:30", "21:00"]
        rows = [(times[i], f["title"], f'{f["studio"]}, dir. {f["who"]}') for i, f in enumerate(films[:5])]
        books = "; ".join(f'{b["title"]} ({b["kind"]}) by {b["who"]}' for b in c["books"][:3])
        gig = c["music"][0] if c["music"] else None
        extra = f"<p>On the bestseller list: {esc(books)}.</p>"
        if gig:
            extra += f'<p>Concert: {esc(gig["title"])}, played by {esc(gig["who"])} in {esc(gig["venue"])}.</p>'
        return box("Culture and the cinema", table(["Time", "Film", "From"], rows) + extra)
    west = [f for f in c["films"] if f["origin"] == "westmark"]
    if west:
        return f"<p class=\"note\">{fill(pick(rng, PHRASES['culture_truth']), {'title': west[0]['title']})}</p>"
    return ""


def holiday(date):
    m, d = date.month, date.day
    if m == 12 and 24 <= d <= 26:
        return "christmas"
    if (m == 12 and d == 31) or (m == 1 and d <= 2):
        return "newyear"
    if m == 5 and d == 1:
        return "mayday"
    if m == 9 and 24 <= d <= 27:
        return "harvest"
    return None


def year_box(state, cfg, date):
    y = date.year
    rows = []
    for m in range(1, 13):
        d = state["wx_month"].get(f"{y}-{m:02d}")
        if d:
            rows.append((f"{date.replace(month=m, day=1):%B}", f'{d["t"] / d["n"]:.1f}', f'{d["mm"]:.0f}'))
    tally = state.get("tally", {}).get(str(y), {})
    start = state.get("year_pop", {}).get(str(y))
    now = round(sum(d["pop"] for d in state["districts"].values()))
    facts = (f"Strikes: {tally.get('strike_start', 0)}. Mine accidents: {tally.get('mine_accident', 0)}. "
             f"Epidemics: {tally.get('epidemic_start', 0)}. Elections: {tally.get('election', 0)}. "
             f"Change in population since the year began: {now - start:+,}.".replace(",", " ") if start else "")
    rec = state.get("records", {})
    recs = ""
    if "tmin" in rec:
        recs = (f" Coldest day on record: {rec['tmin'][0]:.0f} degrees. Warmest: {rec['tmax'][0]:.0f} degrees. "
                f"Heaviest rain: {rec['rain'][0]:.0f} mm.")
    return box(f"The year {y} in brief", f"<p>{esc(PHRASES['year_review'][0])}</p>"
               + table(["Month", "Mean °C", "Rain mm"], rows, "figures") + f"<p>{esc(facts + recs)}</p>")


# ---------------------------------------------------------------- text blocks

def render_event(ev, edition, rng, cfg, pool):
    v = pick(rng, PHRASES["events"][ev["kind"]][edition])
    params = {"district": pick(rng, pool), **ev["params"]}
    return fill(v["h"], params), fill(v["b"], params)


def event_section(state, cfg, edition, rng, n):
    pool = [dd["name"] for dd in cfg["districts"]]
    domestic, foreign = [], []
    chosen = top(state, n)
    for ev in chosen:
        h, b = render_event(ev, edition, rng, cfg, pool)
        (foreign if ev["kind"] in FOREIGN else domestic).append((h, b))
    if not chosen:
        v = pick(rng, PHRASES["quiet"][edition])
        domestic.append((esc(v["h"]), esc(v["b"])))
    return domestic, foreign


def articles(items):
    return "".join(f"<article><h3>{h}</h3><p>{b}</p></article>" for h, b in items)


def forecast_line(state):
    h = state["history"]
    if len(h) < 8:
        return "Too early to forecast. Come back next week."
    trend = (h[-1]["reserve"] - h[-8]["reserve"]) / 7
    if trend < -0.05 and h[-1]["reserve"] > 0:
        return f"At this week's pace the grain reserve of {state['reserve']:.0f} days is empty in about {state['reserve'] / -trend:.0f} days."
    return f"The grain reserve stands at {state['reserve']:.0f} days and is {'steady' if trend > -0.05 else 'falling'}."


def queue_line(state):
    hunger = sum(d["hunger"] for d in state["districts"].values()) / len(state["districts"])
    return (f"Average wait at the bakery: {0.2 + 5.5 * hunger:.1f} hours. "
            f"Black-market bread costs {1 + 2.5 * hunger:.1f} times the shop price.")


def snippets(items, label, rng, state, cfg, count, extra=None):
    """Pick `count` different items from a list, filled with names and districts."""
    district_names = [dd["name"] for dd in cfg["districts"]]
    out = []
    for text in rng.sample(items, min(count, len(items))):
        did = pick(rng, [dd["id"] for dd in cfg["districts"]])
        job = pick(rng, EXTRA["jobs"][did])
        params = {"name": names.person(rng, state), "district": next(dd["name"] for dd in cfg["districts"] if dd["id"] == did),
                  "job": job, "job_hint": job + " ", "n": rng.randint(3, 12), "pct": rng.randint(3, 12)}
        out.append((label, fill(text, params)))
    return out


def filler(state, cfg, kind, rng, date):
    ph = PHRASES
    out = []
    if kind == "morning":
        out.append(("Slogan of the day", esc(pick(rng, ph["slogans"]))))
        out += snippets(ph["human"], "From our districts", rng, state, cfg, 3)
        out += snippets(ph["pledges"], "Pledges", rng, state, cfg, 1)
        out += snippets(ph["ads"], "Small ads", rng, state, cfg, 3)
        out += snippets(ph["letters_morning"], "Letters to the editor", rng, state, cfg, 2)
    else:
        out += snippets(ph["letters_evening"], "A letter we could not print", rng, state, cfg, 1)
        mood = sum(d["rumour"] for d in state["districts"].values()) / len(state["districts"])
        out += snippets(ph["gossip_hot"] if mood > 0.35 else ph["gossip_calm"], "Overheard in the queue", rng, state, cfg, 1)
        out.append(("How to check any figure", esc(pick(rng, ph["tips"]))))
    return "".join(f'<section class="filler"><h4>{t}</h4><p>{b}</p></section>' for t, b in out)


def notices_box(state, cfg, rng, extra=()):
    items = list(extra) + rng.sample(PHRASES["notices"], 3)
    lis = "".join(f"<li>{fill(t, {'name': names.person(rng, state)})}</li>" for t in items)
    return box("From the notice board", f'<ul class="list">{lis}</ul>')


# ---------------------------------------------------------------- the editions

def edition(state, cfg, kind):
    """Return (title, html body, headline text) for 'morning' or 'evening'."""
    day = state["day"]
    date = fictional_date(cfg, day)
    rng = random.Random(f"paper-{cfg['seed']}-{day}-{kind}")
    sunday = date.weekday() == 6
    tag = holiday(date)
    domestic, foreign = event_section(state, cfg, kind, rng, 6 if kind == "morning" else 4)
    lead = domestic[0] if domestic else foreign[0]
    rest = domestic[1:]
    if kind == "morning":
        rows = [(label, official) for (label, official, _) in ledger_rows(state, cfg)]
        mast = (f'<header class="mast"><p class="issue">Vol. {date.year - 1949} · No. {day} · {esc(long_date(date))} · Price 20 haléř</p>'
                f'<h1>People’s Daily Voice</h1><p class="organ">Lidový denní hlas · Organ of the City Committee of the '
                f'Workers’ Party of Železnov</p><p class="motto">Peace · Work · The Bright Future</p></header>')
        holiday_notes = []
        editorial_pool = PHRASES["editorial"][state["regime"]]
        if tag:
            holiday_notes = rng.sample(PHRASES["holidays"][tag]["notices"], min(2, len(PHRASES["holidays"][tag]["notices"])))
            editorial_pool = PHRASES["holidays"][tag]["editorial"]
        body = (mast + f'<section class="lead"><h2>{lead[0]}</h2><p class="lede">{lead[1]}</p></section>'
                f'<div class="cols">{articles(rest)}</div>'
                + box("The Plan in figures", table(["Subject", "This month"], rows, "figures"))
                + f'<div class="grid2">{demography_box(state, cfg, True)}{weather_box(state, cfg)}</div>'
                + f'<div class="grid2">{mood_box(state, cfg, True, rng)}{loyalty_box(state, cfg, True)}</div>'
                + citizen_box(state, cfg, kind)
                + market_box(state, cfg)
                + (f'<section><h3 class="rule">Foreign affairs</h3><div class="cols">{articles(foreign)}</div></section>' if foreign else "")
                + league_box(state, cfg, date)
                + culture_box(state, cfg, kind, rng)
                + (age_box(state, True) if sunday else "")
                + (year_box(state, cfg, date) if (date.month, date.day) == (12, 31) else "")
                + notices_box(state, cfg, rng, holiday_notes)
                + box("Editorial", f"<p>{esc(pick(rng, editorial_pool))}</p>", "editorial")
                + f'<div class="cols">{filler(state, cfg, kind, rng, date)}</div>')
        title = "People’s Daily Voice"
    else:
        rows = ledger_rows(state, cfg)
        mast = (f'<header class="mast leaflet"><p class="issue">Leaflet No. {day} · {esc(long_date(date))} · Copied by hand · '
                f'Read in private · Pass to a trusted friend</p><h1>Voice of Truth</h1>'
                f'<p class="organ">What the morning paper said, and what the counting showed.</p></header>')
        gap = box(f"The Truth Gap today: {state['truth_gap']:.0f}%",
                  f'<p>Average distance between a printed figure and a counted one. Regime by our measure: <b>{esc(state["regime"])}</b>. '
                  f'Autonomy from the Union: {state["autonomy"]:.0f} out of 100.</p>')
        night_note = ""
        if tag:
            night_note = f'<p class="note">{esc(pick(rng, PHRASES["holiday_evening"][tag]))}</p>'
        body = (mast + gap + f'<section class="lead"><h2>{lead[0]}</h2><p class="lede">{lead[1]}</p></section>'
                f'<div class="cols">{articles(rest + foreign)}</div>'
                + box("Corrections", table(["Subject", "Printed this morning", "Counted in truth"], rows, "figures"))
                + mood_box(state, cfg, False, rng)
                + f'<div class="grid2">{demography_box(state, cfg, False)}'
                  f'{box("Queues, prices, forecast", "<p>" + esc(queue_line(state)) + "</p><p>" + esc(forecast_line(state)) + "</p>")}</div>'
                + citizen_box(state, cfg, kind)
                + (age_box(state, False) if sunday else "")
                + night_note + culture_box(state, cfg, kind, rng)
                + f'<div class="cols">{filler(state, cfg, kind, rng, date)}</div>'
                + '<p class="note">Burn your copy after copying. The numbers will be printed again tomorrow, larger than ever.</p>')
        title = "Voice of Truth"
    return title, body, lead[0]
