"""Face overlay opacity."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WirePodConfigEntry
from .entity import WirePodSettingEntity, async_setup_setting_entities, section

PARALLEL_UPDATES = 1


def _has_overlay(settings: dict[str, Any]) -> bool:
    return bool(section(settings, "face").get("overlay_available"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the overlay opacity for every robot that has face overlays."""
    async_setup_setting_entities(
        entry,
        async_add_entities,
        {"overlay_opacity": (_has_overlay, OverlayOpacityNumber)},
    )


class OverlayOpacityNumber(WirePodSettingEntity, NumberEntity):
    """How strongly the face overlay shows."""

    _attr_native_min_value = 10
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> int | None:
        """The opacity in percent."""
        value = section(self.settings, "face").get("overlay_opacity")
        return value if isinstance(value, int) else None

    async def async_set_native_value(self, value: float) -> None:
        """Change it."""
        await self.async_save(face_overlay_opacity=round(value))
