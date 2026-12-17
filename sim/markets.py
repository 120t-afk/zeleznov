"""Daily 'market weather' from the European Central Bank's free reference rates."""
import urllib.request
import xml.etree.ElementTree as ET

from util import clamp

URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def fetch_rates(timeout=10):
    try:
        with urllib.request.urlopen(URL, timeout=timeout) as r:
            root = ET.fromstring(r.read())
        rates = {}
        for el in root.iter():
            if el.get("currency") and el.get("rate"):
                rates[el.get("currency")] = float(el.get("rate"))
        return rates
    except Exception as err:  # offline, blocked, or format changed
        print("ECB rates not available, using last known:", err)
        return {}


def update_rates(state, cfg, live=True):
    fresh = fetch_rates() if live else {}
    known = state.setdefault("rates", {})
    known.update(fresh)
    state["rates_live"] = bool(fresh)
    index = {}
    for res, spec in cfg["resources"].items():
        cur = known.get(spec["currency"], spec["base_rate"])
        index[res] = round(clamp(cur / spec["base_rate"], 0.8, 1.25), 4)
    state["price_index"] = index
