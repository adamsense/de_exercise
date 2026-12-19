---
name: compare-airports
question_types: [compare, lookup]
result_kinds: [comparison, metrics]
---
# Compare airports

## When
The analyst names two to four airports (or cities) and asks how they compare: congestion, growth,
capacity, delays, size. Also a single fact about one airport. Not for "which airports in a region":
use rank-candidates.

## Tools
1. resolve_places for every place name. "LA" has several airports: take the default reading and
   keep the alternatives for the answer.
2. compare_airports with the codes: passengers per year, the trend indexed to 2019, delays.
3. get_airport_metrics with the same codes for load factor and the other rates.

## Output
The side-by-side comparison with the passenger trend chart.

## Reasoning steps
- Answer the question asked (for congestion: delays and load factor first).
- Compare rates and shares, never raw totals, since airports differ greatly in size.
- Say which airport is under more pressure and on which measures; say where they are close.

## Assumptions to state
- How each place name was read (e.g. "LA" as LAX, with BUR, LGB, ONT as alternatives).
- The size difference between the airports, in passengers per year, and that the comparison
  uses rates for that reason.
- Delays are the share of departures 15 or more minutes late (BTS on-time data, 2025), which
  counts reporting carriers only.

## Done when
The comparison is open, and the answer says which airport is more congested and on what evidence.
