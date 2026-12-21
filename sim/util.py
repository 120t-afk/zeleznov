"""Small helpers shared by all modules."""
import datetime
import json
import math
import pathlib


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def blend(old, target, rate):
    """Move `old` a fraction `rate` of the way to `target`."""
    return old + (target - old) * rate


def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-clamp(x, -30.0, 30.0)))


def fictional_date(cfg, day):
    y, m, d = cfg["start_date"]
    return datetime.date(y, m, d) + datetime.timedelta(days=day)


def long_date(d):
    return f"{d:%A}, {d.day} {d:%B} {d.year}"


def num(n):
    """1234567 -> '1 234 567'"""
    return f"{int(round(n)):,}".replace(",", " ")


def pick(rng, items):
    return items[rng.randrange(len(items))]


EXTRA = json.loads((pathlib.Path(__file__).parent / "data" / "extra.json").read_text(encoding="utf-8"))
