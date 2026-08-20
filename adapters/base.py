"""
Abstract interface every platform adapter must implement.

Keeping this interface identical across platforms is what makes the
benchmark fair: the workload runner (bench/workloads.py) never knows or
cares which database it's talking to. Each adapter is responsible for
translating the same logical query into that platform's native query
language / driver calls.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass
class NodeBatch:
    label: str
    ids: Sequence[str]
    properties: Sequence[dict]


@dataclass
class EdgeBatch:
    rel_type: str
    src_ids: Sequence[str]
    dst_ids: Sequence[str]


class GraphDBAdapter(ABC):
    """One instance = one connection to one platform under test."""

    name: str = "base"

    @abstractmethod
    def connect(self) -> None:
        ...

    @abstractmethod
    def close(self) -> None:
        ...

    @abstractmethod
    def wipe(self) -> None:
        """Delete all data so repeated runs start clean."""
        ...

    @abstractmethod
    def create_indexes(self) -> None:
        """Create the one indexed property used by the indexed-lookup
        workload. Must record what was actually created (some free tiers
        cap index count) via self.indexed_properties."""
        ...

    @abstractmethod
    def load_nodes(self, batch: NodeBatch) -> None:
        ...

    @abstractmethod
    def load_edges(self, batch: EdgeBatch) -> None:
        ...

    @abstractmethod
    def one_hop(self, start_id: str) -> list:
        ...

    @abstractmethod
    def two_hop(self, start_id: str) -> list:
        ...

    @abstractmethod
    def three_hop(self, start_id: str) -> list:
        ...

    @abstractmethod
    def point_lookup(self, node_id: str) -> dict:
        ...

    @abstractmethod
    def indexed_lookup(self, value) -> list:
        ...

    @abstractmethod
    def aggregation(self) -> list:
        """Count / group-by over a relationship type or label."""
        ...

    @abstractmethod
    def write_one(self, src_id: str, dst_id: str) -> None:
        """Single small write op, used by the mixed workload."""
        ...

    @abstractmethod
    def footprint(self) -> dict:
        """Whatever the platform exposes about stored size / memory.
        Return {"available": False} if nothing is observable."""
        ...
