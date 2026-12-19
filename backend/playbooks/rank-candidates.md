---
name: rank-candidates
question_types: [rank]
result_kinds: [ranking]
---
# Rank candidate airports

## When
The analyst asks which airports in a region, state or the whole US are good candidates for
terminal expansion, renovation or investment. Also for refining or explaining a ranking already
shown. Not for two to four named airports side by side: use compare-airports.

## Tools
1. resolve_places for the region or state, unless the analyst gave IATA codes.
2. rank_airports with that region or states. Keep hub_sizes to L, M and S unless the analyst asks
   for small (N) airports too; tiny seasonal airports distort a ranking.
3. For a follow-up on a ranking already shown: refine_ranking (drop, add, re-weight) or
   get_result_set (explain), with its id. Do not rank again from scratch.

## Output
The ranked table, which also opens as a map. One ranking per answer.

## Reasoning steps
- Name the top three and, for each, one line of why: the one or two score parts that lift it most.
- Say which part pulls the leader down, if any part sits below 50.
- If an airport is missing a part (no on-time or route data), say its score uses the other parts.

## Assumptions to state
- The airport set: which states, and that it is FAA commercial service airports (hub L, M, S).
- The growth window is 2019 to 2025 boardings.
- The weights used (default 30 / 35 / 20 / 15 for demand growth, capacity pressure, revenue
  quality, feasibility), and that the analyst can change them.
- The score is a relative proxy for renovation potential within US commercial airports, not profit.

## Done when
The ranking is open, and each of the top picks has a one-line why grounded in its part scores.
