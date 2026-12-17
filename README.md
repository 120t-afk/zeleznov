# Železnov

A fictional city of 600 000 in the 1950s Eastern Bloc, simulated by tiny neural networks.
Twice a day a free GitHub Action advances the city and prints two papers:
**People's Daily Voice** (official) and **Voice of Truth** (the night leaflet).

Everything is invented. No real person, party or country is meant.

## Run it on your own computer

    python sim/run.py ff 30 --offline      # fast-forward 30 days
    python sim/run.py morning --offline    # advance a day and print the morning paper
    python sim/run.py evening --offline    # print the evening paper
    python -m http.server -d site 8000     # then open http://localhost:8000

Only Python 3.10 or newer is needed; there are no packages to install.

## Where to tune things

| File | What it controls |
|---|---|
| `sim/config.json` | districts, budget lines, candidate profiles, border rules, lie biases |
| `sim/data/phrases.json` | every sentence the papers can print |
| `sim/politics.py` | elections, regime labels, autonomy, the Union |
| `sim/economy.py` | production, money, food |
| `templates/style.css` | how the papers look |

To start the city over, delete `state.json` and `site/` and run again.
