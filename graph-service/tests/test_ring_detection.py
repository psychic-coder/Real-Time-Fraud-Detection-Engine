"""Unit tests for the framework-free ring-detection core (no live Neo4j)."""

from __future__ import annotations

import pytest

from app.core.ring_detection import RING_MIN_DENSITY, RING_MIN_SIZE, detect_rings


@pytest.fixture
def dense_clique() -> tuple[dict[str, int], list[tuple[str, str]]]:
    # 4 accounts, one community, fully connected: density 6/6 = 1.0.
    accounts = ["C1", "C2", "C3", "C4"]
    communities = {a: 0 for a in accounts}
    edges = [
        ("C1", "C2"), ("C1", "C3"), ("C1", "C4"),
        ("C2", "C3"), ("C2", "C4"),
        ("C3", "C4"),
    ]
    return communities, edges


def test_dense_clique_is_flagged(dense_clique):
    communities, edges = dense_clique
    rings = detect_rings(communities, edges)
    assert len(rings) == 1
    ring = rings[0]
    assert ring.ring_id == 0
    assert ring.size == 4
    assert ring.density == 1.0
    assert ring.account_ids == ("C1", "C2", "C3", "C4")


def test_sparse_pair_is_not_flagged():
    # A normal payer -> merchant pair: too small to be a ring (size < min).
    communities = {"C5": 1, "C6": 1}
    edges = [("C5", "C6")]
    assert detect_rings(communities, edges) == []


def test_respects_min_size(dense_clique):
    communities, edges = dense_clique
    # Raising the size floor above the clique size suppresses the flag.
    assert detect_rings(communities, edges, min_size=5) == []


def test_respects_min_density():
    # 3 accounts but only one edge: density = 1/3 = 0.33 < default 0.4.
    communities = {"C7": 2, "C8": 2, "C9": 2}
    edges = [("C7", "C8")]
    assert detect_rings(communities, edges) == []
    # Lowering the density floor lets the same loose cluster through.
    rings = detect_rings(communities, edges, min_density=0.3)
    assert len(rings) == 1
    assert rings[0].size == 3


def test_cross_community_edges_ignored():
    # Edge between two communities must not inflate either one's density.
    communities = {"A1": 0, "A2": 0, "A3": 0, "B1": 1}
    edges = [("A1", "A2"), ("A1", "A3"), ("A2", "A3"), ("A3", "B1")]
    rings = detect_rings(communities, edges)
    assert len(rings) == 1
    assert rings[0].ring_id == 0
    assert rings[0].density == 1.0


def test_directed_and_duplicate_edges_deduped():
    # SENT_TO is directed; both directions + a duplicate collapse to one edge.
    communities = {"C1": 0, "C2": 0, "C3": 0}
    edges = [("C1", "C2"), ("C2", "C1"), ("C1", "C2"), ("C2", "C3"), ("C1", "C3")]
    rings = detect_rings(communities, edges)
    assert len(rings) == 1
    assert rings[0].density == 1.0


def test_defaults_come_from_env_constants(dense_clique):
    communities, edges = dense_clique
    assert RING_MIN_SIZE == 3
    assert RING_MIN_DENSITY == 0.4
    rings = detect_rings(communities, edges)
    assert rings[0].density >= RING_MIN_DENSITY
    assert rings[0].size >= RING_MIN_SIZE
