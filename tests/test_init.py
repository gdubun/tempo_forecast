"""Tests placeholder : l'intégration s'importe et son manifest est cohérent."""

import json
from pathlib import Path

from custom_components.tempo_forecast import const

MANIFEST = Path(__file__).parents[1] / "custom_components" / "tempo_forecast" / "manifest.json"


def test_manifest_domain_matches_const() -> None:
    assert json.loads(MANIFEST.read_text())["domain"] == const.DOMAIN
