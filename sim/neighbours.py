"""The Union and the four neighbours as simple rule-based actors."""
from events import add
from util import clamp, pick


def step(state, cfg, rng):
    u, nb, ds = state["union"], state["neighbours"], state["districts"]
    state["radio"] = round(clamp(state["radio"] * 0.97), 4)
    mean_hunger = sum(d["hunger"] for d in ds.values()) / len(ds)
    rail = next(dd["name"] for dd in cfg["districts"] if dd["id"] == "rail")

    if rng.random() < 0.02:
        nb["karpatia"]["attitude"] = clamp(nb["karpatia"]["attitude"] + 0.02, -1, 1)
        add(state, "delegation", 0.3, neighbour="Karpatia")
    if u["defiance"] >= 0.4 and state["autonomy"] >= 40 and rng.random() < 0.03:
        u["trade_share"] = clamp(u["trade_share"] - 0.05)
        u["threat"] = clamp(u["threat"] + 0.03)
        nb["dravia"]["attitude"] = clamp(nb["dravia"]["attitude"] + 0.1, -1, 1)
        add(state, "trade_deal", 0.55, neighbour="Dravia")
    elif rng.random() < 0.015:
        u["trade_share"] = clamp(u["trade_share"] - 0.01)
        add(state, "trade_deal", 0.4, neighbour="Alpenland")
    if rng.random() < 0.02 + 0.06 * max(0.0, mean_hunger - 0.3) + 0.04 * u["defiance"]:
        state["radio"] = round(clamp(state["radio"] + 0.25), 4)
        add(state, "radio_campaign", 0.5, neighbour="Westmark")
    if u["defiance"] >= 0.6 and rng.random() < 0.03:
        amount = 300
        state["loan_pool"] += amount
        state["debt"]["west"] += amount
        u["threat"] = clamp(u["threat"] + 0.08)
        nb["westmark"]["attitude"] = clamp(nb["westmark"]["attitude"] + 0.15, -1, 1)
        add(state, "loan_offer", 0.8, neighbour="Westmark", amount=amount)
    if rng.random() < 0.01 + 0.03 * u["threat"]:
        what = pick(rng, ["new advisers", "higher quotas", "a ban on Western goods"])
        if u["threat"] > 0.7:
            what = "frontier exercises"
        u["advisers"] = min(10.0, u["advisers"] + 0.5)
        u["threat"] = clamp(u["threat"] + 0.02)
        add(state, "union_pressure", 0.6 + 0.2 * u["threat"], what=what)
    if rng.random() < 0.01 + 0.03 * u["threat"]:
        add(state, "border_incident", 0.5, district=rail)
