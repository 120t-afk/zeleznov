"""The Brains page: a look at how the citizen networks are learning."""
import random

import brains
from paper import box, esc, spark, table


def lean(s, a, v):
    parts = ["supportive" if s > 0 else "critical"]
    if a > 0.2:
        parts.append("ready to act")
    if v > 0.3:
        parts.append("an informer")
    elif v < -0.3:
        parts.append("a whisperer")
    return ", ".join(parts)


def build(state, cfg):
    n = cfg["brains_per_district"]
    rng = random.Random(cfg["seed"])
    init = {dd["id"]: brains.new_brains(rng, n) for dd in cfg["districts"]}
    openness = cfg["border"][state["border"]]["openness"]
    rows, blocks = [], ""
    for dd in cfg["districts"]:
        did, d, crowd = dd["id"], state["districts"][dd["id"]], state["brains"][dd["id"]]
        hist = state.get("brain_hist", {}).get(did, [])
        now = hist[-1] if hist else 0.0
        past = hist[-31] if len(hist) > 30 else (hist[0] if hist else 0.0)
        pairs = [(a, b) for c0, c1 in zip(init[did], crowd) for a, b in zip(c0["w"], c1["w"])]
        drift = sum(abs(a - b) for a, b in pairs) / max(len(pairs), 1)
        rows.append((dd["name"], f"{now:+.3f}", f"{now - past:+.3f}", f"{100 * d['support']:.0f}%",
                     f"{100 * d['action']:.0f}%", f"{100 * d['informers']:.0f}%", f"{100 * d['whisperers']:.0f}%", f"{drift:.2f}"))
        x = [d["hunger"], d["wage_gap"], d["fear"], d["party"], d["union"], d["national"], d["trust"], d["rumour"], openness]
        cards = ""
        for i, b in enumerate(crowd[:3]):
            s, a, v = brains.forward(b["w"], x)
            cards += (f'<div class="card"><h4>Brain {i + 1}</h4><p>Temper {b["temper"]:.2f}, courage {b["courage"]:.2f}.<br>'
                      f'Average reward {b["base"]:+.3f}.<br>Today: {esc(lean(s, a, v))}.</p></div>')
        blocks += box(dd["name"], f'{spark(hist[-60:])}<div class="cards">{cards}</div>')
    intro = ("<p>Each district holds 20 small neural networks. Every day each one tries a small random change to its "
             "weights and keeps it only if its reward beat its own recent average. <b>Average reward</b> should rise when "
             "the brains learn, but the city around them also changes, so a flat line is normal. <b>Weight drift</b> is how far "
             "the weights have moved from day 0.</p>")
    return (f"<h2>Inside the brains</h2>{intro}"
            + box("All districts", table(["District", "Reward", "Change, 30 days", "Support", "Act", "Inform", "Whisper", "Drift"], rows))
            + blocks)
