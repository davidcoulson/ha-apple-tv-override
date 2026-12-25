"""apple_tv.reload_code is wired to the shared hot_reload.py (tested in ha-hot-reload)."""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from homeassistant import config_entries, loader
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_test_home_assistant,
)

import custom_components
from custom_components import apple_tv

DOMAIN = "apple_tv"
PACKAGE = "custom_components.apple_tv"
REAL = Path(apple_tv.__file__).parent

# The package's own setup needs a device, so the copy gets a stub setup (one sensor)
# that makes the same hot_reload calls as the real one.
STUB_INIT = """

from homeassistant.const import Platform

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass, entry):
    hot_reload.async_register(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hot_reload.async_setup_entry_done(hass)


async def async_unload_entry(hass, entry):
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    hot_reload.unload_entry_done(hass, entry)
"""

STUB_SENSOR = """
from homeassistant.components.sensor import SensorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Stub(entry)])


class Stub(SensorEntity):
    _attr_native_value = "1"

    def __init__(self, entry):
        self._attr_unique_id = entry.entry_id
        self._attr_name = entry.title
"""


@pytest.fixture
async def hass(tmp_path: Path) -> AsyncIterator[HomeAssistant]:
    """A complete Home Assistant (the tests' own `hass` has no config entries)."""
    async with async_test_home_assistant(config_dir=str(tmp_path)) as instance:
        instance.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)  # custom integrations on
        yield instance
        await instance.async_stop(force=True)


@pytest.fixture
def copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Point custom_components at a stubbed copy of the package; undo it afterwards."""
    root = tmp_path / "custom_components"
    shutil.copytree(REAL, root / DOMAIN, ignore=shutil.ignore_patterns("__pycache__"))
    with (root / DOMAIN / "__init__.py").open("a") as init:
        init.write(STUB_INIT)
    (root / DOMAIN / "sensor.py").write_text(STUB_SENSOR)
    manifest = root / DOMAIN / "manifest.json"
    data = json.loads(manifest.read_text())
    data["dependencies"] = []  # zeroconf would open a socket
    manifest.write_text(json.dumps(data))
    saved = {n: m for n, m in sys.modules.items() if n.startswith(PACKAGE)}
    for name in saved:
        del sys.modules[name]
    monkeypatch.setattr(custom_components, "__path__", [str(root)])
    # A reload that succeeds registers the new flow class for good; undo it afterwards.
    if old_flow := config_entries.HANDLERS.get(DOMAIN):
        monkeypatch.setitem(config_entries.HANDLERS, DOMAIN, old_flow)
    yield root / DOMAIN
    for name in [n for n in sys.modules if n.startswith(PACKAGE)]:
        del sys.modules[name]
    sys.modules.update(saved)


async def test_reload_code_is_registered_and_leaves_the_entry_loaded(
    hass: HomeAssistant, copy: Path
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="First",
        data={CONF_NAME: "First", CONF_ADDRESS: "127.0.0.1"},
        unique_id="First",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.services.has_service(DOMAIN, "reload_code")

    old = sys.modules[PACKAGE]
    await hass.services.async_call(DOMAIN, "reload_code", {}, blocking=True)
    await hass.async_block_till_done()

    assert sys.modules[PACKAGE] is not old
    assert entry.state is ConfigEntryState.LOADED
