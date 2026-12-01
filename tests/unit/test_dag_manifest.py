"""The DAG manifest loader fails loudly on a malformed manifest, and the checked-in one parses."""

import pytest

from src.core.dag_manifest import load_dag_manifest, parse_dag_manifest


def test_checked_in_manifest_parses_with_agent_ids_inside_the_units():
    manifest = load_dag_manifest()
    assert manifest.layers
    assert set(manifest.agent_id_to_unit.values()) <= set(manifest.layers)


def test_parse_reads_layers_and_agent_ids():
    text = "units:\n  - {unit: indicagent-a, layer: 0, agent_id: a}\n  - {unit: indicagent-b, layer: 2}\n"
    manifest = parse_dag_manifest(text)
    assert manifest.layers == {"indicagent-a": 0, "indicagent-b": 2}
    assert manifest.agent_id_to_unit == {"a": "indicagent-a"}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "units: []\n",
        "units:\n  - indicagent-a\n",
        "units:\n  - {unit: other-a, layer: 0}\n",
        "units:\n  - {unit: indicagent-a, layer: -1}\n",
        "units:\n  - {unit: indicagent-a, layer: true}\n",
        "units:\n  - {unit: indicagent-a, layer: 0}\n  - {unit: indicagent-a, layer: 1}\n",
        "units:\n  - {unit: indicagent-a, layer: 0, agent_id: x}\n  - {unit: indicagent-b, layer: 0, agent_id: x}\n",
    ],
)
def test_parse_rejects_a_malformed_manifest(text):
    with pytest.raises(ValueError):
        parse_dag_manifest(text)
