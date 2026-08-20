"""
FalkorDB Cloud adapter.

FalkorDB is a graph database built on Redis that speaks (a compatible
subset of) Cypher, with a genuine managed free tier at
https://app.falkordb.cloud — no self-hosting or Docker required, which
is why it replaces the originally-planned self-hosted JanusGraph
comparison. It also happens to be a useful data point for the analysis
section: same query language as CognoDB/Aura/Memgraph, but a very
different storage engine underneath (Redis modules vs. native graph
storage), so latency differences are attributable to the engine, not
the query dialect.
"""

from falkordb import FalkorDB
from .base import GraphDBAdapter, NodeBatch, EdgeBatch


class FalkorDBAdapter(GraphDBAdapter):
    def __init__(self, name: str, host: str, port: int, password: str,
                 graph_name: str = "bench", ssl: bool = True):
        self.name = name
        self._host = host
        self._port = port
        self._password = password
        self._graph_name = graph_name
        self._ssl = ssl
        self._db = None
        self._graph = None
        self.indexed_properties = []

    def connect(self):
        self._db = FalkorDB(host=self._host, port=self._port,
                             password=self._password, ssl=self._ssl)
        self._graph = self._db.select_graph(self._graph_name)

    def close(self):
        pass  # redis-backed client pool; nothing to explicitly close

    def _run(self, query, params=None):
        return self._graph.query(query, params or {})

    def wipe(self):
        try:
            self._graph.delete()
        except Exception:
            pass  # graph didn't exist yet — fine on a fresh instance
        self._graph = self._db.select_graph(self._graph_name)

    def create_indexes(self):
        try:
            self._run("CREATE INDEX FOR (n:Node) ON (n.id)")
            self.indexed_properties.append("Node.id")
        except Exception as e:
            print(f"[{self.name}] id index skipped: {e}")
        try:
            self._run("CREATE INDEX FOR (n:Node) ON (n.group)")
            self.indexed_properties.append("Node.group")
        except Exception as e:
            print(f"[{self.name}] group index skipped: {e}")

    def load_nodes(self, batch: NodeBatch):
        rows = [{"id": i, **p} for i, p in zip(batch.ids, batch.properties)]
        self._run(
            "UNWIND $rows AS row MERGE (n:Node {id: row.id}) SET n += row",
            {"rows": rows},
        )

    def load_edges(self, batch: EdgeBatch):
        rows = [{"src": s, "dst": d} for s, d in zip(batch.src_ids, batch.dst_ids)]
        self._run(
            "UNWIND $rows AS row "
            "MATCH (a:Node {id: row.src}), (b:Node {id: row.dst}) "
            "MERGE (a)-[:FOLLOWS]->(b)",
            {"rows": rows},
        )

    def one_hop(self, start_id: str):
        r = self._run("MATCH (a:Node {id:$id})-[:FOLLOWS]->(b) RETURN b.id LIMIT 200", {"id": start_id})
        return r.result_set

    def two_hop(self, start_id: str):
        r = self._run(
            "MATCH (a:Node {id:$id})-[:FOLLOWS]->()-[:FOLLOWS]->(c) RETURN DISTINCT c.id LIMIT 200",
            {"id": start_id},
        )
        return r.result_set

    def three_hop(self, start_id: str):
        r = self._run(
            "MATCH (a:Node {id:$id})-[:FOLLOWS]->()-[:FOLLOWS]->()-[:FOLLOWS]->(d) "
            "RETURN DISTINCT d.id LIMIT 200",
            {"id": start_id},
        )
        return r.result_set

    def point_lookup(self, node_id: str):
        r = self._run("MATCH (n:Node {id:$id}) RETURN n LIMIT 1", {"id": node_id})
        return r.result_set[0] if r.result_set else None

    def indexed_lookup(self, value):
        r = self._run("MATCH (n:Node {group:$g}) RETURN n.id LIMIT 200", {"g": value})
        return r.result_set

    def aggregation(self):
        r = self._run(
            "MATCH (n:Node)-[rel:FOLLOWS]->() "
            "RETURN n.group AS grp, count(rel) AS c ORDER BY c DESC LIMIT 20"
        )
        return r.result_set

    def write_one(self, src_id: str, dst_id: str):
        self._run(
            "MATCH (a:Node {id:$s}),(b:Node {id:$d}) MERGE (a)-[:FOLLOWS]->(b)",
            {"s": src_id, "d": dst_id},
        )

    def footprint(self):
        return {
            "available": False,
            "note": "FalkorDB doesn't expose stored size via Cypher; "
                     "check the FalkorDB Cloud dashboard for memory usage and record it here.",
        }
