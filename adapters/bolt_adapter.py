"""
Bolt/Cypher adapter.

Covers every platform that speaks Bolt + Cypher through the official
neo4j Python driver: CognoDB Cloud, Neo4j AuraDB Free, and Memgraph
(both Memgraph Cloud and self-hosted Memgraph). Which platform this is
talking to is purely a matter of the URI/credentials passed in — the
query logic is identical, which is exactly what "same logical queries
everywhere" requires.
"""

from neo4j import GraphDatabase
from neo4j.exceptions import TransientError, ServiceUnavailable, SessionExpired
import time
from .base import GraphDBAdapter, NodeBatch, EdgeBatch


class BoltAdapter(GraphDBAdapter):
    def __init__(self, name: str, uri: str, user: str, password: str,
                 database: str = "neo4j", supports_call_size: bool = True,
                 max_retries: int = 5, retry_backoff_s: float = 2.0):
        self.name = name
        self._uri = uri
        self._user = user
        self._password = password
        self._database = database
        self._driver = None
        self.indexed_properties = []
        # Memgraph's Cypher dialect doesn't support some Neo4j-only
        # procedures (e.g. apoc, db.stats). Flag so workloads can adapt.
        self.supports_call_size = supports_call_size
        # Burstable free tiers (CognoDB's c0 instance in particular) can
        # throw Neo.TransientError.General.OutOfTimeError under load —
        # this isn't a real failure, it's the instance being asked to do
        # more than its burst allowance in one query. Retrying with
        # backoff, and using a smaller --batch-size at the loader level,
        # is the correct fix rather than treating it as fatal.
        self._max_retries = max_retries
        self._retry_backoff_s = retry_backoff_s

    def connect(self):
        # liveness_check_timeout makes the driver ping a pooled connection
        # before handing it to a query, instead of finding out it's dead
        # only after trying to use it. Free tiers like CognoDB's c0 seem
        # to close idle connections faster than the driver's default pool
        # assumes, which otherwise shows up as a ServiceUnavailable /
        # "defunct connection" error on the first query after any pause —
        # always recoverable on retry, but costly in wasted round trips.
        self._driver = GraphDatabase.driver(
            self._uri,
            auth=(self._user, self._password),
            liveness_check_timeout=0,  # always re-validate before reuse
            connection_timeout=15.0,  # fail fast with clear error if host is unreachable/paused
        )
        self._driver.verify_connectivity()

    def close(self):
        if self._driver:
            self._driver.close()

    def _run(self, query, **params):
        last_err = None
        for attempt in range(1, self._max_retries + 1):
            try:
                with self._driver.session(database=self._database) as s:
                    return list(s.run(query, **params))
            except (TransientError, ServiceUnavailable, SessionExpired) as e:
                last_err = e
                if attempt == self._max_retries:
                    break
                wait_s = self._retry_backoff_s * attempt
                print(f"[{self.name}] transient error on attempt {attempt}/{self._max_retries} "
                      f"({e.__class__.__name__}: {e}); retrying in {wait_s:.1f}s ...")
                time.sleep(wait_s)
        raise last_err

    def wipe(self):
        # Batched delete to avoid free-tier memory limits on large graphs.
        while True:
            res = self._run(
                "MATCH (n) WITH n LIMIT 10000 DETACH DELETE n RETURN count(n) AS c"
            )
            if not res or res[0]["c"] == 0:
                break

    def create_indexes(self):
        try:
            self._run("CREATE INDEX node_id_idx IF NOT EXISTS FOR (n:Node) ON (n.id)")
            self.indexed_properties.append("Node.id")
        except Exception as e:
            print(f"[{self.name}] index creation skipped: {e}")
        try:
            self._run("CREATE INDEX node_group_idx IF NOT EXISTS FOR (n:Node) ON (n.group)")
            self.indexed_properties.append("Node.group")
        except Exception as e:
            print(f"[{self.name}] group index skipped: {e}")

    def load_nodes(self, batch: NodeBatch):
        rows = [{"id": i, **p} for i, p in zip(batch.ids, batch.properties)]
        self._run(
            f"UNWIND $rows AS row MERGE (n:{batch.label} {{id: row.id}}) "
            f"SET n += row",
            rows=rows,
        )

    def load_edges(self, batch: EdgeBatch):
        rows = [{"src": s, "dst": d} for s, d in zip(batch.src_ids, batch.dst_ids)]
        self._run(
            f"UNWIND $rows AS row "
            f"MATCH (a:Node {{id: row.src}}), (b:Node {{id: row.dst}}) "
            f"MERGE (a)-[:{batch.rel_type}]->(b)",
            rows=rows,
        )

    def one_hop(self, start_id: str):
        return self._run(
            "MATCH (a:Node {id:$id})-[:FOLLOWS]->(b) RETURN b.id AS id LIMIT 200",
            id=start_id,
        )

    def two_hop(self, start_id: str):
        return self._run(
            "MATCH (a:Node {id:$id})-[:FOLLOWS]->()-[:FOLLOWS]->(c) "
            "RETURN DISTINCT c.id AS id LIMIT 200",
            id=start_id,
        )

    def three_hop(self, start_id: str):
        return self._run(
            "MATCH (a:Node {id:$id})-[:FOLLOWS]->()-[:FOLLOWS]->()-[:FOLLOWS]->(d) "
            "RETURN DISTINCT d.id AS id LIMIT 200",
            id=start_id,
        )

    def point_lookup(self, node_id: str):
        r = self._run("MATCH (n:Node {id:$id}) RETURN n LIMIT 1", id=node_id)
        return r[0] if r else None

    def indexed_lookup(self, value):
        return self._run("MATCH (n:Node {group:$g}) RETURN n.id AS id LIMIT 200", g=value)

    def aggregation(self):
        return self._run(
            "MATCH (n:Node)-[r:FOLLOWS]->() RETURN n.group AS grp, count(r) AS c "
            "ORDER BY c DESC LIMIT 20"
        )

    def write_one(self, src_id: str, dst_id: str):
        self._run(
            "MATCH (a:Node {id:$s}),(b:Node {id:$d}) MERGE (a)-[:FOLLOWS]->(b)",
            s=src_id, d=dst_id,
        )

    def footprint(self):
        try:
            r = self._run("CALL db.stats.retrieve('GRAPH COUNTS') YIELD data RETURN data")
            return {"available": True, "raw": r[0]["data"] if r else None}
        except Exception:
            return {"available": False, "note": "db.stats not exposed on this tier/platform"}
