# analytics-brief

**Turns two raw analytics exports into a weekly brief a model wrote and cannot lie in.**

[![CI](https://github.com/adityashuklaa/analytics-brief/actions/workflows/ci.yml/badge.svg)](https://github.com/adityashuklaa/analytics-brief/actions/workflows/ci.yml)

```bash
pip install -r requirements-dev.txt
python -m brief.run --demo      # generates the data, writes out/brief.md
pytest                          # 37 passed
```

No API key needed for any of that — see [Offline by default](#offline-by-default).

---

## The problem this is actually solving

Writing a weekly traffic brief is four hours of the same eight steps
(`bench/manual_protocol.md` lists them). Handing the whole job to an LLM makes
those four hours into ten minutes and makes every number in the output
unverifiable — models paraphrase figures, round inconsistently, and derive
plausible new ones that were never in the data. A brief nobody can trust costs
more than the four hours.

So the work is split, and the split is enforced in code:

| Step | Who does it | Can it invent a number? |
|---|---|---|
| Validate the exports | `brief/ingest.py` | no |
| Compute the comparisons | `brief/metrics.py` | no |
| Decide what is worth reporting | `brief/findings.py` | no |
| Write the prose | Claude (`brief/narrate.py`) | **checked mechanically** |

### The grounding gate

The model receives findings that already contain every number. After it
answers, `narrate.check()` re-reads the draft and rejects it if:

* it printed a number that is not in the findings — including a *correct* one it
  derived, like the sum of two figures it was given, or a rounding of one;
* it cited a finding id that does not exist;
* any paragraph cites nothing at all.

Violations go back to the model as an error and it rewrites. After three
attempts the run **fails and writes nothing**, because a brief that cites
numbers the data does not support is the failure this repo exists to prevent.

```
>>> check("The two periods together came to 10,317 sessions [TR-01].", findings)
['the number 10,317 does not appear in any finding; remove it or say it qualitatively']
```

That number is arithmetically right — 3,629 + 6,688 — and still rejected. The
model is not permitted to compute.

## Offline by default

With no `ANTHROPIC_API_KEY`, `brief/offline.py` renders the same findings
deterministically and the output is labelled `mode: offline` in the markdown
header and the JSON. It is a renderer, not a model, and the brief says so.

It also passes the same grounding gate — tested — so CI exercises the gate on
every push rather than leaving it to run only when someone has a key.

## What it finds

Two failure modes, because they are different questions. *Did it change* is
period over period. *Is that unusual for this page* is a robust z-score against
the page's own history, using median absolute deviation so the outlier being
hunted does not inflate the spread it is measured against.

Two bugs worth keeping in the history, both caught by tests that are still here:

* **Sundays were an anomaly.** Scoring the latest day against all previous days
  flagged every page every weekend. It now scores against the same weekday only
  (`test_a_quiet_weekend_is_not_an_anomaly`).
* **Average position 196.** Summing a rate metric across days. Position is now
  an impression-weighted mean (`test_position_is_impression_weighted_not_summed`).

Rejected rows are a finding, not a footnote: below 98% acceptance the brief
leads with the fact that it describes only the rows that survived.

## The time saving

`python -m brief.bench` measures the automated run here and now, over N runs.
It will not print a saving unless `bench/manual_baseline.json` contains real
timings somebody recorded doing `bench/manual_protocol.md` by hand — the shipped
file is a template marked `recorded: false`, and there is a test asserting it
stays refused.

```
automated: 0.057s median of 5 runs (0.034-0.344s), offline narration
no time saving reported: bench/manual_baseline.json is still the template
```

A percentage with no provenance is not a smaller claim, it is a different kind
of thing. Record your own baseline and the number becomes yours.

## Data

Synthetic, generated from a fixed seed by `data/generate.py`, in the same
schemas as the real GA4 and Search Console exports. Two changes are injected on
known dates — an organic collapse and a paid lift — and the tests assert the
pipeline surfaces both, so the demo is a fixture rather than a screenshot.

## Layout

```
data/generate.py     synthetic GA4 + Search Console exports, fixed seed
brief/ingest.py      schema contract, per-row rejection with reasons
brief/metrics.py     period comparison, impression-weighted rates, robust z
brief/findings.py    thresholds -> findings, each with numbers and evidence
brief/narrate.py     Claude narration + the grounding gate
brief/offline.py     deterministic narration for keyless runs
brief/render.py      markdown + JSON, both carrying provenance
brief/run.py         the one command
brief/bench.py       measures the run; refuses to invent a saving
tests/               37 tests
```

## Verification

```bash
pytest -q                       # 37 passed
python -m brief.run --demo      # writes out/brief.md and out/brief.json
python -m brief.bench           # measures; reports no saving until you record one
```

CI runs the first two on every push, with no API key configured.

MIT licensed. The exports are synthetic; no client data is in this repository.
