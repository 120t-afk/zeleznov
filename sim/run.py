"""Entry point.   python sim/run.py morning | evening | ff N   [--offline]

morning : advance the city one day, then print People's Daily Voice
evening : print Voice of Truth for the current day (advances first if the city is brand new)
ff N    : fast-forward N days without printing (for testing)
"""
import argparse
import datetime
import html
import json
import pathlib
import shutil
import string
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sim"))

import brainpage  # noqa: E402
import league  # noqa: E402
import markets  # noqa: E402
import paper  # noqa: E402
import world  # noqa: E402
from util import fictional_date, long_date, num  # noqa: E402

CFG = json.loads((ROOT / "sim" / "config.json").read_text(encoding="utf-8"))
STATE_FILE = ROOT / "state.json"
SITE = ROOT / "site"
PAGE = string.Template((ROOT / "templates" / "page.html").read_text(encoding="utf-8"))


def load_state():
    if STATE_FILE.exists():
        return world.migrate(json.loads(STATE_FILE.read_text(encoding="utf-8")), CFG)
    return world.new_state(CFG)


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def write_page(path, title, body, root="", theme=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PAGE.substitute(title=title, body=body, root=root, theme=theme), encoding="utf-8")


def publish(state, kind):
    date = fictional_date(CFG, state["day"])
    title, body, headline = paper.edition(state, CFG, kind)
    name = f"{date.isoformat()}-{kind}.html"
    theme = "leaflet-page" if kind == "evening" else ""
    write_page(SITE / "editions" / name, title, body, root="../", theme=theme)
    state["last_edition"][kind] = {"file": f"editions/{name}", "headline": headline, "date": long_date(date), "day": state["day"]}
    build_site(state)
    print(f"Wrote {name}")


CHRONICLE = {
    "election": "Election: the {winner} line won {votes} percent, and the seat of leadership moved to {seat}.",
    "plan_result": "The plan period closed at {pct} percent, while the press reported {official_pct}.",
    "regime_change": "The regime changed from {old} to {label}.",
    "strike_start": "A strike began in {district}.",
    "mine_accident": "{n} miners died in a collapse in the Coal Basin.",
    "famine_warning": "The grain reserve fell to {days} days.",
    "famine_deaths": "{n} people died of hunger in a single day.",
    "epidemic_start": "An epidemic began in the districts.",
    "emigration_wave": "{n} people left the city in a single day.",
    "loan_offer": "{neighbour} lent the city {amount} million crowns.",
    "union_pressure": "The Union asked for {what}.",
}


def chronicle_body(state):
    """The city's memory: the biggest events, newest first, grouped by month."""
    items = state.get("chronicle", [])
    if not items:
        return "<h2>Chronicle</h2><p>Nothing has been recorded yet.</p>"
    out, month = "<h2>Chronicle of Železnov</h2><p>The biggest events of the city, as the Voice of Truth would record them.</p>", None
    for e in reversed(items):
        d = datetime.date.fromisoformat(e["date"])
        if (d.year, d.month) != month:
            month = (d.year, d.month)
            out += f"<h3 class=\"rule\">{d:%B %Y}</h3>"
        if "text" in e:
            line = html.escape(e["text"])
        else:
            if e["kind"] in CHRONICLE:
                line = paper.fill(CHRONICLE[e["kind"]], {"district": "the city", **e["params"]})
            else:
                v = paper.PHRASES["events"][e["kind"]]["evening"][0]
                line = paper.fill(v["h"], {"district": "the city", **e["params"]})
        out += f"<p><b>{d.day} {d:%B}.</b> {line}</p>"
    return out


def build_site(state):
    SITE.mkdir(exist_ok=True)
    shutil.copy(ROOT / "templates" / "style.css", SITE / "style.css")
    write_page(SITE / "rules.html", "Rules", (ROOT / "templates" / "rules.html").read_text(encoding="utf-8"))
    cards = ""
    for kind, label in (("morning", "People’s Daily Voice"), ("evening", "Voice of Truth")):
        e = state["last_edition"].get(kind)
        if e:
            cards += (f'<section class="box"><h4>{label}</h4><h3><a href="{e["file"]}">{e["headline"]}</a></h3>'
                      f'<p>{html.escape(e["date"])}, issue {e["day"]}</p></section>')
    real = paper.measured(state)
    leader = league.standings(state)[0]
    rows = [("Day", state["day"]), ("Population", num(real["population"])), ("Regime, by our measure", state["regime"]),
            ("Autonomy from the Union", f'{state["autonomy"]:.0f} / 100'), ("Truth Gap", f'{state["truth_gap"]:.0f}%'),
            ("Grain reserve", f'{state["reserve"]:.0f} days'),
            ("League leader", f"{leader[1]}, {leader[2]['pts']} points"),
            ("Exchange rates", "live from the ECB" if state.get("rates_live") else "last known")]
    body = ('<header class="mast"><h1>Železnov</h1><p class="organ">A city of 600 000 that no one has seen</p></header>'
            f'<div class="grid2">{cards}</div><section class="box"><h3>The city today</h3>'
            f'{paper.table(["", ""], rows)}'
            '<p class="note"><a href="brains.html">Inside the brains: how the citizens are learning</a> · '
            '<a href="chronicle.html">The chronicle of the city</a></p></section>')
    write_page(SITE / "index.html", "Železnov", body)
    write_page(SITE / "brains.html", "Brains", brainpage.build(state, CFG))
    write_page(SITE / "chronicle.html", "Chronicle", chronicle_body(state))
    files = sorted((SITE / "editions").glob("*.html"), reverse=True)
    items = "".join(f'<li><a href="editions/{f.name}">{f.stem.replace("-morning", " · morning").replace("-evening", " · evening")}</a></li>' for f in files)
    write_page(SITE / "archive.html", "Archive", f'<h2>Archive</h2><ul class="list">{items}</ul>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["morning", "evening", "ff"])
    ap.add_argument("days", nargs="?", type=int, default=0)
    ap.add_argument("--offline", action="store_true", help="skip downloading exchange rates")
    args = ap.parse_args()
    state = load_state()
    markets.update_rates(state, CFG, live=not args.offline)
    if args.mode == "ff":
        for _ in range(args.days):
            world.tick(state, CFG)
        print(f"Now at day {state['day']}")
    elif args.mode == "morning":
        world.tick(state, CFG)
        publish(state, "morning")
    else:
        if state["day"] == 0:
            world.tick(state, CFG)
        publish(state, "evening")
    save_state(state)


if __name__ == "__main__":
    main()
