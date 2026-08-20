"""
ArangoDB adapter (ArangoDB Oasis free tier or self-hosted, capped).

Uses AQL via python-arango. Stored as a directed edge collection
"follows" between vertices in "nodes", mirroring the schema used by
the Bolt adapter (label Node, relationship FOLLOWS, property `group`).
"""

import hashlib

from arango import ArangoClient
from .base import GraphDBAdapter, NodeBatch, EdgeBatch


class ArangoAdapter(GraphDBAdapter):
    name = "arangodb"

    def __init__(self, hosts: str, user: str, password: str, db_name: str = "bench"):
        self._hosts = hosts
        self._user = user
        self._password = password
        self._db_name = db_name
        self._client = None
        self._db = None
        self.indexed_properties = []

    def connect(self):
        self._client = ArangoClient(hosts=self._hosts)
        sys_db = self._client.db("_system", username=self._user, password=self._password)
        if not sys_db.has_database(self._db_name):
            sys_db.create_database(self._db_name)
        self._db = self._client.db(self._db_name, username=self._user, password=self._password)
        if not self._db.has_collection("nodes"):
            self._db.create_collection("nodes")
        if not self._db.has_collection("follows"):
            self._db.create_collection("follows", edge=True)

    def close(self):
        pass  # python-arango uses stateless HTTP sessions, nothing to close

    def wipe(self):
        self._db.collection("follows").truncate()
        self._db.collection("nodes").truncate()

    def create_indexes(self):
        nodes = self._db.collection("nodes")
        nodes.add_persistent_index(fields=["node_id"], unique=True)
        self.indexed_properties.append("nodes.node_id")
        nodes.add_persistent_index(fields=["group"])
        self.indexed_properties.append("nodes.group")

    def load_nodes(self, batch: NodeBatch):
        docs = [{"_key": nid, "node_id": nid, **p} for nid, p in zip(batch.ids, batch.properties)]
        self._db.collection("nodes").insert_many(docs, overwrite=True)

    def load_edges(self, batch: EdgeBatch):
        docs = [self._edge_doc(s, d) for s, d in zip(batch.src_ids, batch.dst_ids)]
        self._db.collection("follows").insert_many(docs, overwrite=True)

    @staticmethod
    def _edge_doc(src_id: str, dst_id: str):
        # A deterministic key makes the AQL adapter's idempotency match
        # Cypher MERGE: duplicate input rows and the mixed write workload do
        # not inflate the graph with parallel copies of the same edge.
        edge_key = hashlib.sha256(f"{src_id}\0{dst_id}".encode()).hexdigest()
        return {"_key": edge_key, "_from": f"nodes/{src_id}", "_to": f"nodes/{dst_id}"}

    def _aql(self, query, bind_vars=None):
        return list(self._db.aql.execute(query, bind_vars=bind_vars or {}))

    def one_hop(self, start_id: str):
        return self._aql(
            "FOR v IN 1..1 OUTBOUND @start follows LIMIT 200 RETURN v.node_id",
            {"start": f"nodes/{start_id}"},
        )

    def two_hop(self, start_id: str):
        return self._aql(
            "FOR v IN 2..2 OUTBOUND @start follows LIMIT 200 RETURN DISTINCT v.node_id",
            {"start": f"nodes/{start_id}"},
        )

    def three_hop(self, start_id: str):
        return self._aql(
            "FOR v IN 3..3 OUTBOUND @start follows LIMIT 200 RETURN DISTINCT v.node_id",
            {"start": f"nodes/{start_id}"},
        )

    def point_lookup(self, node_id: str):
        r = self._aql("RETURN DOCUMENT(@id)", {"id": f"nodes/{node_id}"})
        return r[0] if r else None

    def indexed_lookup(self, value):
        return self._aql(
            "FOR n IN nodes FILTER n.group == @g LIMIT 200 RETURN n.node_id",
            {"g": value},
        )

    def aggregation(self):
        return self._aql(
            "FOR e IN follows "
            "  LET src = DOCUMENT(e._from) "
            "  COLLECT grp = src.group WITH COUNT INTO c "
            "  SORT c DESC LIMIT 20 RETURN {grp, c}"
        )

    def write_one(self, src_id: str, dst_id: str):
        self._db.collection("follows").insert(self._edge_doc(src_id, dst_id), overwrite=True)

    def footprint(self):
        try:
            props = self._db.collection("nodes").statistics()
            return {"available": True, "raw": props}
        except Exception:
            return {"available": False, "note": "collection statistics not exposed on this tier"}
