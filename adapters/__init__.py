import os
from pathlib import Path

from dotenv import load_dotenv

from .bolt_adapter import BoltAdapter
from .arango_adapter import ArangoAdapter
from .falkordb_adapter import FalkorDBAdapter


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def build_adapter(platform_cfg: dict):
    """Create the platform adapter using credentials from .env."""
    kind = platform_cfg["kind"]
    name = platform_cfg["name"]

    def env(key):
        val = os.environ.get(key)
        if not val:
            raise RuntimeError(
                f"Missing required env var {key} for platform '{name}'. "
                f"Add it to {PROJECT_ROOT / '.env'}."
            )
        return val

    if kind == "bolt":
        return BoltAdapter(
            name=name,
            uri=env(platform_cfg["uri_env"]),
            user=env(platform_cfg["user_env"]),
            password=env(platform_cfg["password_env"]),
            database=platform_cfg.get("database", "neo4j"),
            supports_call_size=platform_cfg.get("supports_call_size", True),
        )

    if kind == "arangodb":
        return ArangoAdapter(
            hosts=env(platform_cfg["hosts_env"]),
            user=env(platform_cfg["user_env"]),
            password=env(platform_cfg["password_env"]),
            db_name=platform_cfg.get("database", "bench"),
        )

    if kind == "falkordb":
        return FalkorDBAdapter(
            name=name,
            host=env(platform_cfg["host_env"]),
            port=int(env(platform_cfg["port_env"])),
            password=env(platform_cfg["password_env"]),
            graph_name=platform_cfg.get("graph_name", "bench"),
            ssl=platform_cfg.get("ssl", True),
        )

    raise ValueError(f"Unknown adapter kind: {kind}")