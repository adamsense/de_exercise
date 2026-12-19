"""Reviewer step 1, in code: every number in the answer must come from a tool result.

The model may round (41% for 0.4123) and rescale (21.4M for 21,400,000), but not invent or
compute numbers. Small counts and years are ignored.
"""

import re

NUM = re.compile(
    r"(?<![\w.])(?<![A-Za-z]-)\$?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*(%|percent|[MBK]\b|million|billion|thousand)?",
    re.IGNORECASE)
SCALE = {"m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9, "k": 1e3, "thousand": 1e3}


def _strip(text: str) -> str:
    text = re.sub(r"\{\d+:([^}]*)\}", r"\1", text)  # {2:near capacity} -> near capacity
    return re.sub(r"<[^>]+>", "", text)


def written_numbers(text: str) -> list[tuple[str, float, float, bool]]:
    """(as written, value, rounding tolerance, is_percent) for each number in prose."""
    out = []
    for m in NUM.finditer(_strip(text)):
        whole, frac, unit = m.group(1), m.group(2) or "", (m.group(3) or "").lower()
        value = float(whole.replace(",", "") + ("." + frac if frac else ""))
        tol = 0.5 * 10 ** -len(frac) if frac else 0.5
        pct = unit in ("%", "percent")
        scale = SCALE.get(unit, 1)
        if not pct and not frac and scale == 1 and (value <= 12 or 1990 <= value <= 2035):
            continue  # ranks, small counts, years
        out.append((m.group(0).strip(), value * scale, tol * scale, pct))
    return out


def allowed_values(obj, acc: set[float] | None = None) -> set[float]:
    """Every number in tool results (data and text), plus its percent form."""
    acc = set() if acc is None else acc
    if isinstance(obj, bool) or obj is None:
        return acc
    if isinstance(obj, (int, float)):  # prose writes a decline as "down 5%", so match the size too
        acc.update({float(obj), float(obj) * 100, abs(float(obj)), abs(float(obj)) * 100})
    elif isinstance(obj, str):
        for _, v, _, _ in written_numbers(obj):
            acc.add(v)
        for m in re.finditer(r"\d+(?:\.\d+)?", obj.replace(",", "")):
            acc.add(float(m.group()))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            allowed_values(k, acc)
            allowed_values(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            allowed_values(v, acc)
    return acc


def unsupported_numbers(texts: list[str], evidence) -> list[str]:
    allowed = allowed_values(evidence)
    bad = []
    for t in texts:
        for shown, v, tol, _ in written_numbers(t):
            if not any(abs(v - a) <= tol + 1e-9 for a in allowed):
                bad.append(shown)
    return bad
