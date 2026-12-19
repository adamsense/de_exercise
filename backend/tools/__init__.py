"""Tool registry. Add new tools to SPECS (see the add-agent-tool skill).

Each tool returns (content, artifact): the model reads a compact JSON string, the UI and the
reviewer get the full ToolResult as the artifact.
"""

from collections.abc import Callable

from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from . import airports, demand, documents, live, results, routes, sql, web
from .base import ToolResult

# (function, args model). Order is the order the model sees them.
SPECS: list[tuple[Callable[..., ToolResult], type[BaseModel]]] = [
    (airports.resolve_places, airports.ResolveArgs),
    (airports.rank_airports, airports.RankArgs),
    (airports.compare_airports, airports.CompareArgs),
    (airports.get_airport_metrics, airports.MetricsArgs),
    (routes.route_distance_bands, routes.DistanceArgs),
    (routes.top_routes, routes.TopRoutesArgs),
    (demand.demand_gap_signals, demand.DemandArgs),
    (documents.search_documents, documents.SearchArgs),
    (results.get_result_set, results.GetArgs),
    (results.refine_ranking, results.RefineArgs),
    (sql.run_sql, sql.SqlArgs),
    (live.live_traffic, live.LiveArgs),
    (web.web_search, web.WebSearchArgs),
    (web.fetch_url, web.FetchArgs),
    (web.propose_override, web.OverrideArgs),
]


def _wrap(fn: Callable[..., ToolResult]) -> Callable[..., tuple[str, dict]]:
    def run(**kwargs) -> tuple[str, dict]:
        try:
            res = fn(**kwargs)
        except Exception as e:  # noqa: BLE001 - a tool bug becomes an honest gap, not a crash
            res = ToolResult.fail(f"{fn.__name__} failed: {type(e).__name__}: {e}")
        return res.for_model(), res.model_dump()
    return run


def build_tools(extra: list[tuple[Callable[..., ToolResult], type[BaseModel]]] | None = None) -> list[StructuredTool]:
    return [
        StructuredTool.from_function(func=_wrap(fn), name=fn.__name__, description=fn.__doc__ or "",
                                     args_schema=schema, response_format="content_and_artifact")
        for fn, schema in SPECS + (extra or [])
    ]


ALL_TOOLS = build_tools()
