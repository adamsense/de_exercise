"""`python -m backend.tools --list` prints the tools the agent sees."""

from . import ALL_TOOLS

for t in ALL_TOOLS:
    print(f"{t.name}: {t.description.splitlines()[0]}")
