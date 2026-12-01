"""Load and validate the service DAG manifest (production/dag_manifest.yaml).

The manifest is the one hand-kept registry of every indicagent unit: its DAG layer (lower is
upstream) and, for a daemon that exports persistence_consumer_lag, its agent_id label. The
service auditor reads it for report order and the agent_id to unit map; the complexity census and
the base-class compliance test read it instead of parsing a dict literal. Pure functions over the
parsed YAML; a malformed manifest raises, never degrades to an empty registry.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

MANIFEST_PATH = Path(__file__).resolve().parents[2] / "production" / "dag_manifest.yaml"


@dataclass(frozen=True)
class DagManifest:
    layers: dict[str, int]  # unit name -> DAG layer
    agent_id_to_unit: dict[str, str]  # persistence_consumer_lag agent_id label -> unit


def parse_dag_manifest(text: str) -> DagManifest:
    document = yaml.safe_load(text)
    entries = document.get("units") if isinstance(document, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("dag manifest: top-level 'units' must be a non-empty list")
    layers: dict[str, int] = {}
    agent_ids: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"dag manifest: each unit entry must be a mapping, got {entry!r}")
        unit, layer = entry.get("unit"), entry.get("layer")
        if not isinstance(unit, str) or not unit.startswith("indicagent-"):
            raise ValueError(f"dag manifest: bad unit name {unit!r}")
        if isinstance(layer, bool) or not isinstance(layer, int) or layer < 0:
            raise ValueError(
                f"dag manifest: {unit} layer must be a non-negative int, got {layer!r}"
            )
        if unit in layers:
            raise ValueError(f"dag manifest: duplicate unit {unit}")
        layers[unit] = layer
        agent_id = entry.get("agent_id")
        if agent_id is not None:
            if not isinstance(agent_id, str) or agent_id in agent_ids:
                raise ValueError(f"dag manifest: bad or duplicate agent_id {agent_id!r} on {unit}")
            agent_ids[agent_id] = unit
    return DagManifest(layers=layers, agent_id_to_unit=agent_ids)


def load_dag_manifest(path: Path = MANIFEST_PATH) -> DagManifest:
    return parse_dag_manifest(path.read_text(encoding="utf-8"))
