"""Recalculate the redacted Phase 3 observations with Python's standard library."""
import csv
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ENGINES = {"native", "swamp"}
TOKENS = ("cached", "uncached", "output", "reasoning", "total")


def read(filename):
    with (HERE / filename).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def main():
    runs = read("live.csv")
    events = read("model-calls.csv")
    calls = {r["label"]: r for r in events}
    check(len(calls) == len(events), "duplicate decision label")
    for call in calls.values():
        cached, uncached, output, reasoning, total = (int(call[k]) for k in TOKENS)
        check(min(cached, uncached, reasoning) >= 0 and reasoning <= output and
              cached + uncached + output == total, "token mismatch")

    check([int(r["index"]) for r in runs] == list(range(1, 56)), "run order")
    check(all(r["status"] == "HEALTHY" and r["gait"] == r["exact"] == "True" and
              (r["reads"], r["peers"], r["steps"]) == ("12", "16", "4") for r in runs),
          "incomplete result")
    direct = runs[:40]
    for n in range(20):
        pair = direct[2*n:2*n+2]
        check({r["engine"] for r in pair} == ENGINES and
              all(r["mode"] == "phrase" and int(r["pair"]) == n+1 and r["calls"] == "0" and
                  all(r[k] == "" for k in TOKENS) for r in pair), "direct pairing")
    check(sum(r["engine"] == "native" for r in direct[::2]) == 10, "first-engine balance")
    for engine in sorted(ENGINES):
        rows = [r for r in direct if r["engine"] == engine]
        print(engine, "mean workflow and chat ms",
              *(round(mean(float(r[k]) for r in rows), 3) for k in ("workflow_ms", "chat_ms")))

    used = set()
    for n in range(1, 6):
        block = runs[40+3*(n-1):40+3*n]
        check({(r["mode"], r["engine"]) for r in block} ==
              {("step", "native"), ("extract", "native"), ("extract", "swamp")}, "pilot arms")
        for row in block:
            labels = ([f"block-{n}-step-{i}" for i in range(1, 5)] if row["mode"] == "step"
                      else [f"block-{n}-" + row["engine"]])
            check(int(row["pair"]) == n and len(labels) == int(row["calls"]) and
                  used.isdisjoint(labels), "decision attribution")
            used.update(labels)
            for key in (*TOKENS, "model_ms"):
                check(sum(int(calls[label][key]) for label in labels) == int(row[key]), key)
    remaining = set(calls) - used
    check(len(remaining) == 6 and all("replay" in label for label in remaining), "replay scope")
    for mode, engine in [("step", "native"), ("extract", "native"), ("extract", "swamp")]:
        rows = [r for r in runs if r["mode"] == mode and r["engine"] == engine]
        print(mode, engine, "mean tokens", mean(int(r["total"]) for r in rows),
              "mean end-to-end ms", round(mean(float(r["end_to_end_ms"]) for r in rows), 2))


if __name__ == "__main__":
    main()
