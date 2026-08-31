# The manual protocol

This is the process the pipeline replaces. Time yourself doing it, on the same
two exports the pipeline reads, and record each run in `manual_baseline.json`.
Until somebody does that, `python -m brief.bench` reports the automated time and
refuses to claim a saving — which is the point.

Do the steps in order. Stop the clock when you have a brief you would actually
send, not when the numbers are on screen.

1. Open both exports and check them: date range complete, no sampling notice,
   no duplicated rows from a re-export, no blank metric cells.
2. Build the period-over-period comparison for sessions by page — the last 14
   days against the 14 before them.
3. Repeat it for conversions by page and sessions by channel.
4. Decide which moves are real. A page that swings every week at 20% is not
   news at 20%; a quiet page at 20% might be. Check each candidate against its
   own recent history, and against the same weekday, so a Sunday does not read
   as a collapse.
5. Weight the Search Console positions by impressions before averaging them,
   then find the queries that lost ground.
6. Check whether the ranking losses and the traffic losses touch the same pages.
7. Write the summary. Every number in it has to be traced back to a cell you
   actually computed, which in practice means checking each one twice.
8. Re-read it for numbers you rounded differently in two places.

Steps 1 through 6 are what `brief/ingest.py`, `brief/metrics.py` and
`brief/findings.py` do. Step 7 is what the model does, and step 8 is what
`brief/narrate.py` enforces mechanically instead of by re-reading.
