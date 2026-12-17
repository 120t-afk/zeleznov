"""Builds the two newspapers from the simulation state and the phrase library.

Every sentence comes from a template filled with facts of the day, so the paper
never says anything the simulation did not do.
"""
import html
import json
import pathlib
import random

from demography import BAND_NAMES
from events import top
from politics import lie_factors
from util import fictional_date, long_date, num, pick

PHRASES = json.loads((pathlib.Path(__file__).parent / "data" / "phrases.json").read_text(encoding="utf-8"))
FOREIGN = {"union_pressure", "trade_deal", "loan_offer", "radio_campaign", "border_incident", "delegation"}
LEDGER = [  # key, label, how to format, unit shown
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
    return esc(template.format_map(Safe(params)))


def spark(values, w=280, h=46):
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{2 + i * (w - 4) / (len(values) - 1):.1f},{h - 4 - (v - lo) / span * (h - 8):.1f}"
                   for i, v in enumerate(values))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" role="img" aria-label="trend">'
            f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>')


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


def table(head, rows, css=""):
    th = "".join(f"<th>{esc(c)}</th>" for c in head)
    tr = "".join("<tr>" + "".join(f"<td>{esc(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{css}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def person(rng):
    n = PHRASES["names"]
    return f"{pick(rng, n['first'])} {pick(rng, n['last'])}"


def render_event(ev, edition, rng, cfg, district_pool):
    variants = PHRASES["events"][ev["kind"]][edition]
    v = pick(rng, variants)
    params = {"district": pick(rng, district_pool), **ev["params"]}
    return fill(v["h"], params), fill(v["b"], params)


def event_section(state, cfg, edition, rng, n):
    pool = [dd["name"] for dd in cfg["districts"]]
    chosen = top(state, n)
    domestic, foreign = [], []
    for ev in chosen:
        h, b = render_event(ev, edition, rng, cfg, pool)
        (foreign if ev["kind"] in FOREIGN else domestic).append((h, b))
    if not chosen:
        v = pick(rng, PHRASES["quiet"][edition])
        domestic.append((esc(v["h"]), esc(v["b"])))
    return domestic, foreign


def articles(items, tag="h3"):
    return "".join(f"<article><{tag}>{h}</{tag}><p>{b}</p></article>" for h, b in items)


def demography_box(state, cfg, official, rng):
    d, f = state["demo"], lie_factors(state, cfg)
    real = measured(state)
    k = (lambda key, v: round(v * f[key])) if official else (lambda key, v: v)
    births, deaths = k("births", d["births"]), k("deaths", d["deaths"])
    arrivals, departures = k("arrivals", d["arrivals"]), k("departures", d["departures"])
    pop = real["population"] * (f["population"] if official else 1)
    net = births - deaths + arrivals - departures
    sign = "+" if net >= 0 else "-"
    rows = [("Born", births), ("Died", deaths),
            ("Welcomed" if official else "Arrived", arrivals),
            ("Travelled abroad" if official else "Left", departures),
            ("Net change", f"{sign}{abs(net)}"), ("Population", num(pop))]
    chart = "" if official else spark([x["pop"] for x in state["history"][-30:]])
    return f'<section class="box"><h3>Population today</h3>{table(["", "Persons"], rows)}{chart}</section>'


def age_box(state, official):
    bands = state["demo"]["bands"]
    total = sum(bands)
    rows = [(BAND_NAMES[i], num(b), f"{100 * b / total:.1f}%") for i, b in enumerate(bands)]
    dep = (bands[0] + bands[3]) / max(bands[1] + bands[2], 1)
    note = (f"Children under 15 are {100 * bands[0] / total:.0f} percent of the people: a young, growing nation."
            if official else f"There are {dep:.2f} children and pensioners for every person of working age.")
    return (f'<section class="box"><h3>{"The people grow" if official else "Age of the people, this week"}</h3>'
            f'{table(["Age", "Persons", "Share"], rows)}<p>{esc(note)}</p></section>')


def weather_box(state):
    w = state["weather"]
    key = "cold" if w["temp"] < 2 else "wet" if w["rain"] > 1.3 else "dry" if w["rain"] < 0.8 else "mixed"
    return (f'<section class="box"><h3>Weather and harvest outlook</h3><p>{esc(PHRASES["weather"][key])} '
            f'Temperature {w["temp"]:.0f} degrees; rain index {w["rain"]:.1f}.</p></section>')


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
    hours = 0.2 + 5.5 * hunger
    price = 1 + 2.5 * hunger
    return (f"Average wait at the bakery: {hours:.1f} hours. Black-market bread costs {price:.1f} times the shop price.")


def filler(state, cfg, edition, rng):
    names = [dd["name"] for dd in cfg["districts"]]
    ph = PHRASES
    out = []
    if edition == "morning":
        out.append(("Slogan of the day", esc(pick(rng, ph["slogans"]))))
        for _ in range(2):
            out.append(("From our districts", fill(pick(rng, ph["human"]), {"name": person(rng), "district": pick(rng, names)})))
        c = ph["clubs"]
        a, b = rng.sample(c, 2)
        out.append(("Sport", fill(pick(rng, ph["sport"]), {"club1": a, "club2": b, "s1": rng.randint(0, 4),
                                                           "s2": rng.randint(0, 3), "crowd": num(rng.randint(800, 9000))})))
        out.append(("Small ads", fill(pick(rng, ph["ads"]), {"name": person(rng), "district": pick(rng, names)})))
        out.append(("Letters to the editor", esc(pick(rng, ph["letters_morning"]))))
    else:
        for _ in range(2):
            out.append(("A letter we could not print", esc(pick(rng, ph["letters_evening"]))))
        out.append(("How to check any figure", esc(pick(rng, ph["tips"]))))
    return "".join(f'<section class="filler"><h4>{t}</h4><p>{b}</p></section>' for t, b in out)


def edition(state, cfg, kind):
    """Return (title, html body, headline text) for 'morning' or 'evening'."""
    day = state["day"]
    date = fictional_date(cfg, day)
    rng = random.Random(f"paper-{cfg['seed']}-{day}-{kind}")
    is_sunday = date.weekday() == 6
    domestic, foreign = event_section(state, cfg, kind, rng, 6 if kind == "morning" else 5)
    lead = domestic[0] if domestic else foreign[0]
    rest = domestic[1:]
    if kind == "morning":
        rows = [(label, official) for (label, official, _) in ledger_rows(state, cfg)]
        mast = (f'<header class="mast"><p class="issue">Vol. {date.year - 1949} · No. {day} · {esc(long_date(date))} · Price 20 haléř</p>'
                f'<h1>People’s Daily Voice</h1><p class="organ">Lidový denní hlas · Organ of the City Committee of the '
                f'Workers’ Party of Železnov</p><p class="motto">Peace · Work · The Bright Future</p></header>')
        body = (mast + f'<section class="lead"><h2>{lead[0]}</h2><p class="lede">{lead[1]}</p></section>'
                f'<div class="cols">{articles(rest)}</div>'
                f'<section class="box"><h3>The Plan in figures</h3>{table(["Subject", "This month"], rows, "figures")}</section>'
                f'<div class="grid2">{demography_box(state, cfg, True, rng)}{weather_box(state)}</div>'
                + (age_box(state, True) if is_sunday else "")
                + (f'<section><h3 class="rule">Foreign affairs</h3><div class="cols">{articles(foreign)}</div></section>' if foreign else "")
                + f'<section class="box editorial"><h3>Editorial</h3><p>{esc(pick(rng, PHRASES["editorial"][state["regime"]]))}</p></section>'
                + f'<div class="cols">{filler(state, cfg, kind, rng)}</div>')
        title = "People’s Daily Voice"
    else:
        rows = ledger_rows(state, cfg)
        mast = (f'<header class="mast leaflet"><p class="issue">Leaflet No. {day} · {esc(long_date(date))} · Copied by hand · '
                f'Read in private · Pass to a trusted friend</p><h1>Voice of Truth</h1>'
                f'<p class="organ">What the morning paper said, and what the counting showed.</p></header>')
        gap = (f'<section class="box"><h3>The Truth Gap today: {state["truth_gap"]:.0f}%</h3>'
               f'<p>Average distance between a printed figure and a counted one. Regime by our measure: <b>{esc(state["regime"])}</b>. '
               f'Autonomy from the Union: {state["autonomy"]:.0f} out of 100.</p></section>')
        corr = (f'<section class="box"><h3>Corrections</h3>{table(["Subject", "Printed this morning", "Counted in truth"], rows, "figures")}</section>')
        body = (mast + gap + f'<section class="lead"><h2>{lead[0]}</h2><p class="lede">{lead[1]}</p></section>'
                f'<div class="cols">{articles(rest + foreign)}</div>' + corr
                + f'<div class="grid2">{demography_box(state, cfg, False, rng)}'
                  f'<section class="box"><h3>Queues, prices, forecast</h3><p>{esc(queue_line(state))}</p><p>{esc(forecast_line(state))}</p></section></div>'
                + (age_box(state, False) if is_sunday else "")
                + f'<div class="cols">{filler(state, cfg, kind, rng)}</div>'
                + '<p class="note">Burn your copy after copying. The numbers will be printed again tomorrow, larger than ever.</p>')
        title = "Voice of Truth"
    return title, body, lead[0]
