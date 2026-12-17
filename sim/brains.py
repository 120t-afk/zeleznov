"""Citizen brains: tiny neural networks that learn by trial and error.

Each brain has 9 inputs, 8 hidden units and 3 outputs (107 weights):
  outputs = (support the leadership, take collective action, informer/whisperer)
Learning rule: try a small random change to the weights every day and keep it
only if the brain's reward beat its own running average.
"""
import math

from util import clamp, sigmoid

N_IN, N_HID, N_OUT = 9, 8, 3
N_W = N_HID * N_IN + N_HID + N_OUT * N_HID + N_OUT  # 107
SIGMA = 0.04


def new_brains(rng, n):
    return [{
        "w": [round(rng.uniform(-0.6, 0.6), 3) for _ in range(N_W)],
        "base": 0.0,
        "temper": round(rng.uniform(0.6, 1.4), 2),
        "courage": round(rng.uniform(0.6, 1.4), 2),
    } for _ in range(n)]


def forward(w, x):
    hid = []
    for h in range(N_HID):
        s = w[72 + h]
        o = h * N_IN
        for j in range(N_IN):
            s += w[o + j] * x[j]
        hid.append(math.tanh(s))
    out = []
    for k in range(N_OUT):
        s = w[104 + k]
        o = 80 + k * N_HID
        for h in range(N_HID):
            s += w[o + h] * hid[h]
        out.append(s)
    support = math.tanh(out[0])
    action = sigmoid(2.0 * out[1] - 3.0)  # near 0.05 when undecided
    voice = math.tanh(out[2])
    return support, action, voice


def step_all(state, cfg, rng):
    """Every brain acts and learns. Updates strike levels and shares."""
    repression = clamp(state["levels"]["security"] / 1.3)
    openness = cfg["border"][state["border"]]["openness"]
    for dd in cfg["districts"]:
        d = state["districts"][dd["id"]]
        x = [d["hunger"], d["wage_gap"], d["fear"], d["party"], d["union"],
             d["national"], d["trust"], d["rumour"], openness]
        n = acts = sup = inf = wis = 0
        for b in state["brains"][dd["id"]]:
            delta = [rng.gauss(0.0, SIGMA) for _ in range(N_W)]
            trial = [w + dl for w, dl in zip(b["w"], delta)]
            s, a, v = forward(trial, x)
            satisfaction = 1.0 - (0.4 * d["hunger"] + 0.3 * d["wage_gap"]
                                  + 0.1 * d["fear"] + 0.2 * (1.0 - d["trust"]))
            need = (0.6 * d["wage_gap"] + 0.4 * d["hunger"]) * b["temper"]
            cost = d["fear"] * repression * 1.2 * b["courage"]
            reward = (0.5 * (satisfaction - 0.5) + a * (need - cost)
                      + 0.15 * s * (d["trust"] - 0.5)
                      + 0.2 * v * (d["party"] - d["rumour"]))
            if reward > b["base"]:
                b["w"] = [round(clamp(w + dl, -3.0, 3.0), 3) for w, dl in zip(b["w"], delta)]
            b["base"] = round(0.95 * b["base"] + 0.05 * reward, 4)
            n += 1
            acts += a
            sup += 1 if s > 0 else 0
            inf += 1 if v > 0.3 else 0
            wis += 1 if v < -0.3 else 0
        d["action"] = acts / n
        d["support"] = sup / n
        d["informers"] = inf / n
        d["whisperers"] = wis / n
        d["strike"] = clamp(d["strike"] + (clamp(1.6 * d["action"]) - d["strike"]) * 0.25)
