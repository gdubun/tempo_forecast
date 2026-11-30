"""La carte Lovelace du README référence de vraies entités et son template se rend."""

import re
from pathlib import Path

import pytest
import yaml
from homeassistant.helpers.template import Template

README = Path(__file__).parents[1] / "README.md"


def _card() -> dict:
    text = README.read_text()
    section = text.split("## Carte Lovelace d'exemple", 1)[1]
    block = re.search(r"```yaml\n(.*?)```", section, re.S).group(1)
    return yaml.safe_load(block)


def _entity_ids(card: dict) -> set[str]:
    found: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "entity" and isinstance(value, str):
                    found.add(value)
                walk(value)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, str) and item.startswith("sensor."):
                    found.add(item)
                walk(item)

    walk(card)
    # Entités citées dans les templates (hors préfixes du type '..._j_' ~ i)
    for match in re.finditer(r"'(sensor\.[a-z0-9_]+[a-z0-9])'", yaml.safe_dump(card)):
        found.add(match.group(1))
    return found


@pytest.fixture(autouse=True)
def frozen_time(freezer):
    freezer.move_to("2026-11-30T12:00:00+01:00")


async def test_card_entities_exist_in_french(hass, config_entry, mock_client):
    hass.config.language = "fr"
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    card = _card()
    ids = _entity_ids(card)
    ids |= {f"sensor.tempo_forecast_prevision_j_{i}" for i in range(1, 7)}
    missing = sorted(e for e in ids if hass.states.get(e) is None)
    assert not missing, missing

    markdown = next(c for c in card["cards"] if c["type"] == "markdown")
    rendered = Template(markdown["content"], hass).async_render(parse_result=False)
    assert "| mar. 01/12 | 🔴 | Rouge quasi certain (100 %) |" in rendered
    assert "🔴 **Prochain rouge prévu : 01/12**" in rendered
    assert "(dans 1 j, 100 %)" in rendered
    assert "❔" not in rendered


async def test_card_without_data(hass, config_entry, mock_client):
    hass.config.language = "fr"
    mock_client.async_get_consumption_short_term.return_value = {}
    mock_client.async_get_consumption_weekly.return_value = {}
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    markdown = next(c for c in _card()["cards"] if c["type"] == "markdown")
    rendered = Template(markdown["content"], hass).async_render(parse_result=False)
    assert "Aucun jour rouge prévu sur 6 jours." in rendered
    assert "| mar. 01/12 | ❔ | Données manquantes |" in rendered
