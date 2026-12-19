"""Named regions and common city aliases. Static reference data, versioned with the code."""

REGIONS: dict[str, list[str]] = {
    "New England": ["CT", "MA", "ME", "NH", "RI", "VT"],
    "Mid-Atlantic": ["NY", "NJ", "PA", "DE", "MD", "DC"],
    "Southeast": ["VA", "WV", "NC", "SC", "GA", "FL", "AL", "MS", "TN", "KY"],
    "Midwest": ["OH", "MI", "IN", "IL", "WI", "MN", "IA", "MO", "ND", "SD", "NE", "KS"],
    "South Central": ["TX", "OK", "AR", "LA"],
    "Mountain West": ["MT", "ID", "WY", "CO", "UT", "NV", "AZ", "NM"],
    "Pacific Northwest": ["WA", "OR"],
    "West Coast": ["CA", "OR", "WA"],
    "California": ["CA"],
    "Alaska": ["AK"],
    "Hawaii": ["HI"],
}

# Ambiguous city names: first code is the default reading, the rest are mentioned as alternatives.
CITY_ALIASES: dict[str, list[str]] = {
    "la": ["LAX", "BUR", "LGB", "ONT", "SNA"],
    "los angeles": ["LAX", "BUR", "LGB", "ONT", "SNA"],
    "santa ana": ["SNA"],
    "orange county": ["SNA"],
    "john wayne": ["SNA"],
    "sf": ["SFO", "OAK", "SJC"],
    "san francisco": ["SFO", "OAK", "SJC"],
    "bay area": ["SFO", "OAK", "SJC"],
    "nyc": ["JFK", "LGA", "EWR"],
    "new york": ["JFK", "LGA", "EWR"],
    "chicago": ["ORD", "MDW"],
    "washington": ["DCA", "IAD", "BWI"],
    "dc": ["DCA", "IAD", "BWI"],
    "houston": ["IAH", "HOU"],
    "dallas": ["DFW", "DAL"],
    "boston": ["BOS"],
    "logan": ["BOS"],
    "portland": ["PDX", "PWM"],
    "anchorage": ["ANC"],
}
