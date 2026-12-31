"""Habitat mode, bedtime and test features."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_BEDTIME, DEFAULT_WAKEUP
from .coordinator import WirePodConfigEntry, WirePodCoordinator
from .entity import (
    SettingCheck,
    WirePodSettingEntity,
    async_setup_setting_entities,
    section,
)

PARALLEL_UPDATES = 1

# switches of a removed option, taken out of Home Assistant on start
GONE = ("style_viccyware", "style_wallyos")


def _available(name: str) -> SettingCheck:
    return lambda s: bool(section(s, name).get("available"))


def _is_wallyos(settings: dict[str, Any]) -> bool:
    # test features belong to wire-pod's page for WallyOS robots
    return bool(settings.get("version"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches for every robot that has these settings."""
    ent_reg = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if ent.domain == "switch" and ent.unique_id.endswith(tuple(f"_{k}" for k in GONE)):
            ent_reg.async_remove(ent.entity_id)
    kinds = {
        "habitat": (_available("habitat"), HabitatSwitch),
        "bedtime_enabled": (_available("sleep_times"), BedtimeSwitch),
        "test_features": (_is_wallyos, TestFeaturesSwitch),
    }
    async_setup_setting_entities(entry, async_add_entities, kinds)


class HabitatSwitch(WirePodSettingEntity, SwitchEntity):
    """Habitat mode."""

    @property
    def is_on(self) -> bool:
        """On or off."""
        return section(self.settings, "habitat").get("value") == "on"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn it on."""
        await self.async_save(habitat="on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn it off."""
        await self.async_save(habitat="off")


class BedtimeSwitch(WirePodSettingEntity, SwitchEntity):
    """Bedtime on or off; on uses the bedtime and wake-up time entities."""

    @property
    def is_on(self) -> bool:
        """On while a bedtime is set."""
        times = section(self.settings, "sleep_times")
        return bool(times.get("bedtime") and times.get("wakeup"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set a bedtime (22:00 to 07:00 unless times are set)."""
        times = section(self.settings, "sleep_times")
        await self.async_save(
            sleep_times={
                "bedtime": times.get("bedtime") or DEFAULT_BEDTIME,
                "wakeup": times.get("wakeup") or DEFAULT_WAKEUP,
            }
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Remove the bedtime; he sleeps when he likes."""
        await self.async_save(sleep_times={"bedtime": "", "wakeup": ""})


class TestFeaturesSwitch(WirePodSettingEntity, SwitchEntity):
    """Shows the Test features section on wire-pod's robot page."""

    @property
    def is_on(self) -> bool:
        """On or off."""
        return bool(self.settings.get("test_features"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Show it."""
        await self.async_save(test_features=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Hide it."""
        await self.async_save(test_features=False)
