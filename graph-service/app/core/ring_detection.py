"""Framework-free fraud-ring detection core."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Iterable, Mapping

# Rings are small: fewer accounts than this are noise, not collusion.
RING_MIN_SIZE: int = int(os.getenv("RING_MIN_SIZE", "3"))
# Rings are dense: density = actual/possible edges; mules reusing devices/IPs
# form tight clusters unlike sparse legitimate neighbourhoods.
RING_MIN_DENSITY: float = float(os.getenv("RING_MIN_DENSITY", "0.4"))


@dataclass(frozen=True)
class Ring:
    ring_id: int
    account_ids: tuple[str, ...]
    size: int
    density: float


@dataclass
class _Community:
    accounts: set[str] = field(default_factory=set)
    edges: set[frozenset[str]] = field(default_factory=set)


def _normalise_edges(edges: Iterable[tuple[str, str]]) -> set[frozenset[str]]:
    unique: set[frozenset[str]] = set()
    for a, b in edges:
        if a == b:
            continue
        unique.add(frozenset((a, b)))
    return unique


def _possible_edges(size: int) -> int:
    return size * (size - 1) // 2


def detect_rings(
    communities: Mapping[str, int],
    edges: Iterable[tuple[str, str]],
    min_size: int = RING_MIN_SIZE,
    min_density: float = RING_MIN_DENSITY,
) -> list[Ring]:
    """Flag communities meeting the ring size + density thresholds."""
    grouped: dict[int, _Community] = {}
    for account_id, community_id in communities.items():
        grouped.setdefault(community_id, _Community()).accounts.add(account_id)

    for pair in _normalise_edges(edges):
        a, b = tuple(pair)
        ca = communities.get(a)
        cb = communities.get(b)
        if ca is not None and ca == cb:
            grouped[ca].edges.add(pair)

    rings: list[Ring] = []
    for community_id, community in grouped.items():
        size = len(community.accounts)
        if size < min_size:
            continue
        possible = _possible_edges(size)
        density = len(community.edges) / possible if possible else 0.0
        if density < min_density:
            continue
        rings.append(
            Ring(
                ring_id=community_id,
                account_ids=tuple(sorted(community.accounts)),
                size=size,
                density=round(density, 4),
            )
        )

    rings.sort(key=lambda r: (r.density, r.size), reverse=True)
    return rings
