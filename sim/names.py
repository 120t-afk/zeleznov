"""Names of a multilingual city: Hungarian, Czech, Slovak and Polish.

Listed names are used as written. Because a list runs out, new names are also
made by combining a forename with a surname of the same nation and gender.
"""
import json
import pathlib

from util import EXTRA, pick

_DATA = json.loads((pathlib.Path(__file__).parent / "data" / "names.json").read_text(encoding="utf-8"))
POOLS = {}
for _nation, _g in _DATA.items():
    POOLS[_nation] = {}
    for _gender in ("men", "women"):
        _full = _g[_gender]
        POOLS[_nation][_gender] = (sorted({n.split(" ", 1)[0] for n in _full}),
                                   sorted({n.split(" ", 1)[1] for n in _full}), _full)


def person(rng, state=None, gender=None, nation=None):
    """A full name. gender: 'men', 'women' or None. Remembers recent names in `state`."""
    nations = [n for n in POOLS]
    if nation is None:
        nation = rng.choices(nations, weights=[EXTRA["nation_weights"].get(n, 1) for n in nations])[0]
    gender = gender or pick(rng, ["men", "women"])
    fore, sur, full = POOLS[nation][gender]
    recent = state.setdefault("recent_names", []) if state is not None else []
    name = pick(rng, full)
    for _ in range(8):
        name = pick(rng, full) if rng.random() < 0.35 else f"{pick(rng, fore)} {pick(rng, sur)}"
        if name not in recent:
            break
    if state is not None:
        recent.append(name)
        del recent[:-150]
    return name
