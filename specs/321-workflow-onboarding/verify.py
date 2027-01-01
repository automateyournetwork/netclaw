"""Check the two sanitized exhibits without reading any private Studio state."""
import csv
from decimal import Decimal
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    with path.open(encoding="utf-8", newline="") as handle:
        records = list(csv.DictReader(handle))
    result = {(int(item["pair"]), item["engine"]): item for item in records}
    require(len(result) == len(records) == 40 and set(result) == {
        (pair, engine) for pair in range(1, 21) for engine in ("native", "swamp")
    }, "Expected one row per pair and engine.")
    return result


def main():
    old = load(ROOT.parent / "320-workflow-operations/chat-accuracy.csv")
    current = load(ROOT / "receipt-replay.csv")
    for key, row in current.items():
        require(row["oldVerbatim"] == old[key]["verbatim"] in {"True", "False"}, "Original result changed.")
        require(all(row[k] == "True" for k in ("traceVerified", "receiptExact", "handlerExact")),
                "Unconfirmed replay.")
    copied = sum(row["oldVerbatim"] == "True" for row in current.values())
    require(copied == 12, "Unexpected number of exact model replies.")
    print(f"Historical model replies {copied}/40 exact. Verified lookups and handler replays 40/40 exact.")

    data = json.loads((ROOT / "analysis-pair.json").read_text(), parse_float=Decimal)
    require(data["scenario"] == "ops" and data["version"] == 1 and data["pairs"] == [[1, 2]]
            and data["pairCount"] == data["nativeFirst"] == 1 and data["swampFirst"] == 0, "Unexpected sample.")
    fields = {"cached", "uncached", "output", "total", "calls", "workflowMs"}
    for engine in ("native", "swamp"):
        item = data[engine]
        require(set(item) == fields and item["workflowMs"] > 0 and item["calls"] > 0
                and all(type(item[k]) is int and item[k] >= 0 for k in fields - {"workflowMs"})
                and item["cached"] + item["uncached"] + item["output"] == item["total"],
                "Inconsistent counters.")
    diff = {k: data["swamp"][k] - data["native"][k] for k in fields}
    require(diff == data["swampMinusNative"], "Incorrect benchmark differences.")
    print(f"Single analysis pair. Swamp minus native {diff['total']:+} tokens and {diff['workflowMs']:+} ms.")


if __name__ == "__main__":
    main()
