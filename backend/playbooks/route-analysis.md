---
name: route-analysis
question_types: [route_share]
result_kinds: [distance_bands, routes]
---
# Route analysis

## When
The analyst asks what share of an airport's flights or passengers go long-haul, international, or
to particular places, or which routes an airport serves. Not for congestion or growth: use
compare-airports.

## Tools
1. resolve_places, unless the analyst gave an IATA code.
2. route_distance_bands with the code. Keep the 3,000-mile cutoff unless the analyst gives another.
3. top_routes if the analyst asks where the flights go, or to name the long-haul routes.

## Output
The distance bands view: the share in every band, not one number.

## Reasoning steps
- Give the long-haul share as both departures and passengers, and say which the headline uses.
- Show how the rest splits across the bands, and name the main long-haul destinations.
- Check the data fits the question. Before answering, ask: could flights this data leaves out
  change the picture?

## Assumptions to state
- Long-haul means over 3,000 miles here; definitions vary and the analyst can change it.
- The data is scheduled passenger service only (BTS T-100 class F, 2025). Cargo and charter flights
  are not counted.
- For Anchorage (ANC) say this plainly: it is one of the world's largest cargo hubs, and most of its
  long-haul flights are cargo, so a passenger-only figure says nothing about its cargo traffic.

## Done when
The bands are open, the headline share is stated with its cutoff and its unit (departures or
passengers), and the cargo exclusion is said.
