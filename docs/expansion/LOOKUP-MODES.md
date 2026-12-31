# Explicit bounded CPU lookup variants

Ordinary exact-Tiny scalar raw-ID generation preserves legacy lookup and off by
default. Explicit `lookup-suffix` expands the exact suffix-match search from four
to sixteen history tokens; `lookup-repeat` requires two identical terminal
periods of at most eight tokens, then proposes continuation of that period.
`lookup-adaptive` uses the sixteen-token suffix proposal and the existing
cost-per-committed-token controller: two measured target-only windows before
exploration, a bounded depth cap of four, conservative selection and suppression
on memory pressure, unknown available memory or battery operation. All modes
only commit ordinary target greedy decisions and stop on the original EOS,
length, deadline or invalid-state guard; no proposal alone is output.

An explicit trace includes proposed vs accepted vs target-committed IDs and
adaptive candidate/selected widths, current pressure and measured elapsed
nanoseconds. Actual comparative speed, grouped Tiny speculation, learned MTP,
DFlash/DSpark/EAGLE, physical GPU and other models are not implied. Separate
draft artifact policy and target identity controls remain unchanged.
