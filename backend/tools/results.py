"""Reuse and refine saved result sets, so follow-ups don't recompute or re-fetch."""

from pydantic import BaseModel, Field

from .airports import rank_airports
from .base import ToolResult, load_result_set


class GetArgs(BaseModel):
    result_set_id: str = Field(description="Id such as rs_1a2b3c4d from an earlier answer")


def get_result_set(result_set_id: str) -> ToolResult:
    """Read an earlier result (ranking, comparison, distance bands) by id. Use for follow-ups that
    ask why or about an item already shown, instead of recomputing."""
    rs = load_result_set(result_set_id)
    if not rs:
        return ToolResult.fail(f"no result set {result_set_id}")
    return ToolResult(summary=f"{rs['kind']} '{rs['title']}'", data=rs["data"], sources=rs["sources"],
                      result_set_id=rs["id"])


class RefineArgs(BaseModel):
    result_set_id: str = Field(description="The ranking to refine")
    exclude: list[str] | None = Field(None, description="IATA codes to drop")
    include: list[str] | None = Field(None, description="IATA codes to put back")
    weights: dict[str, float] | None = Field(None, description="New part weights (any scale)")


def refine_ranking(result_set_id: str, exclude: list[str] | None = None,
                   include: list[str] | None = None, weights: dict[str, float] | None = None) -> ToolResult:
    """Change an existing ranking: drop or add airports, or re-weight the parts. Same data, scores
    recomputed in code. The workspace updates the open tab instead of opening a new one."""
    rs = load_result_set(result_set_id)
    if not rs or rs["kind"] != "ranking":
        return ToolResult.fail(f"{result_set_id} is not a ranking")
    p = rs["params"]
    excl = (set(p.get("exclude") or []) | {c.upper() for c in exclude or []}) - \
        {c.upper() for c in include or []}
    res = rank_airports(region=p.get("region"), states=p.get("states"), codes=p.get("codes"),
                        weights={**p["weights"], **(weights or {})}, exclude=sorted(excl),
                        hub_sizes=p.get("hub_sizes"), top_n=p.get("top_n", 15), include_overrides=p.get("include_overrides", True))
    if res.ok:
        res.data["refines"] = result_set_id
    return res
