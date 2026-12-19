---
name: demand-gap-analysis
question_types: [demand_gap]
result_kinds: [demand_gap]
---
# Demand gap analysis

## When
The analyst asks whether an airport has unmet demand, is capacity constrained, or why demand is
not being served. Not for ranking several airports: use rank-candidates.

## Tools
1. resolve_places, unless the analyst gave an IATA code.
2. demand_gap_signals with the code: load factor, delays, passenger growth against seat growth,
   each with its percentile among US commercial airports.
3. search_documents for the why: runway layout, weather, slot or gate limits, airport plans.
   Search with the airport code and a short topic, e.g. "SFO runway capacity".

## Output
The demand gap signals view. Document passages go in the answer as cited notes.

## Reasoning steps
- Say whether the signals point the same way: high load factor, high delays and passengers
  growing faster than seats together suggest demand the airport cannot serve.
- Give the why from the documents, each claim with its document and page.
- Say what would change the view (e.g. a runway project, or airlines adding seats).

## Assumptions to state
- Unmet demand is estimated from proxies, not measured. No public data counts travellers who
  could not fly.
- The proxies: load factor (passengers over seats), the share of delayed departures, and passenger
  growth against seat growth, 2019 to 2025.
- If no document covers the airport, say the why is not sourced.

## Done when
The signals are open, the answer says plainly that the gap is estimated, and every why has a
document behind it or is marked as unsourced.
