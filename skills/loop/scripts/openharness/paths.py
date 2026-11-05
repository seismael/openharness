"""Resolve the project's durable knowledge and runtime state directories.

Knowledge is project context that outlives a session; loop state is the runtime
ledger set. Both have a canonical location and a legacy fallback chain, so an
existing project keeps working while new projects get one layout.
"""

from __future__ import annotations

from pathlib import Path

CANONICAL_STATE = ".agents/loop"
CANONICAL_KNOWLEDGE = ".agents/knowledge"

STATE_CANDIDATES = (CANONICAL_STATE, ".loop")
KNOWLEDGE_CANDIDATES = (
    CANONICAL_KNOWLEDGE,
    ".agents/loop/knowledge",
    ".loop/knowledge",
    "docs/knowledge",
)


def _resolve(root: Path, candidates: tuple[str, ...], create: bool) -> Path:
    for relative in candidates:
        candidate = root / relative
        if candidate.is_dir():
            return candidate
    target = root / candidates[0]
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_state_dir(root: str | Path, *, create: bool = False) -> Path:
    """Return the existing loop-state directory, preferring ``.agents/loop``."""
    return _resolve(Path(root), STATE_CANDIDATES, create)


def resolve_knowledge_dir(root: str | Path, *, create: bool = False) -> Path:
    """Return the existing knowledge directory, preferring ``.agents/knowledge``."""
    return _resolve(Path(root), KNOWLEDGE_CANDIDATES, create)
