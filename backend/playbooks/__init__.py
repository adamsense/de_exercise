"""Runtime playbooks: one short markdown file per kind of question, loaded by the agent at run time.

Intake reads the question type; the planner may chain several playbooks for a multi-part question.
The agent, synthesizer and reviewer each get the chosen playbooks in their prompt.
"""

from dataclasses import dataclass
from pathlib import Path

DIR = Path(__file__).parent
DEFAULT = "default"


@dataclass(frozen=True)
class Playbook:
    name: str
    question_types: tuple[str, ...]
    result_kinds: tuple[str, ...]
    body: str

    @property
    def when(self) -> str:
        """The first paragraph of the When section: what the planner sees to choose."""
        part = self.body.split("## When", 1)[1].split("##", 1)[0].strip()
        return " ".join(part.split())


def _parse(path: Path) -> Playbook:
    _, front, body = path.read_text().split("---", 2)
    meta = {}
    for line in front.strip().splitlines():
        key, _, val = line.partition(":")
        val = val.strip()
        meta[key.strip()] = tuple(v.strip() for v in val.strip("[]").split(",") if v.strip()) \
            if val.startswith("[") else val
    return Playbook(meta["name"], meta["question_types"], meta["result_kinds"], body.strip())


PLAYBOOKS: dict[str, Playbook] = {p.name: p for p in map(_parse, sorted(DIR.glob("*.md")))}


def for_question_type(question_type: str) -> Playbook:
    return next((p for p in PLAYBOOKS.values() if question_type in p.question_types),
                PLAYBOOKS[DEFAULT])


def for_result_kind(kind: str) -> Playbook:
    return next((p for p in PLAYBOOKS.values() if kind in p.result_kinds), PLAYBOOKS[DEFAULT])


def select(intake: dict, plan_playbooks: list[str], result_kinds: dict[str, str]) -> list[Playbook]:
    """The playbooks for this turn, in order. A plan's own list wins (chaining); a follow-up on an
    earlier result uses that result's playbook; otherwise the question type decides."""
    names = [n for n in plan_playbooks if n in PLAYBOOKS]
    if names:
        return [PLAYBOOKS[n] for n in dict.fromkeys(names)]
    rid = intake.get("result_set_id")
    if intake.get("intent") in ("refinement", "explanation") and rid in result_kinds:
        return [for_result_kind(result_kinds[rid])]
    return [for_question_type(intake.get("question_type") or "other")]


def menu() -> str:
    """One line per playbook, for the planner."""
    return "\n".join(f"- {p.name}: {p.when}" for p in PLAYBOOKS.values())


def render(playbooks: list[Playbook]) -> str:
    if len(playbooks) == 1:
        return f"Playbook for this question:\n\n{playbooks[0].body}"
    return "This question chains playbooks; follow them in order:\n\n" + "\n\n".join(
        f"[{i}] {p.body}" for i, p in enumerate(playbooks, 1))
