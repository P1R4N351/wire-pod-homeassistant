"""Restart and power off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WirePodError
from .const import DOMAIN
from .coordinator import WirePodConfigEntry
from .entity import WirePodSettingEntity, async_setup_setting_entities, section

PARALLEL_UPDATES = 1


def _has_power(settings: dict[str, Any]) -> bool:
    return bool(section(settings, "power").get("available"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add Restart and Power off for every robot that has them."""
    async_setup_setting_entities(
        entry,
        async_add_entities,
        {
            "restart": (_has_power, PowerButton),
            "power_off": (_has_power, PowerButton),
        },
    )


async def async_power(entity: WirePodSettingEntity, action: str) -> None:
    """Restart or power off the robot through wire-pod."""
    try:
        await entity.coordinator.client.power(entity.serial, action)
    except WirePodError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="power_failed",
            translation_placeholders={"error": str(err)},
        ) from err


class PowerButton(WirePodSettingEntity, ButtonEntity):
    """Restart or power off. After powering off, his back button turns him on."""

    @property
    def device_class(self) -> ButtonDeviceClass | None:
        """Restart has its own device class."""
        return ButtonDeviceClass.RESTART if self._action == "restart" else None

    @property
    def _action(self) -> str:
        return self._attr_translation_key or ""

    async def async_press(self) -> None:
        """Send it."""
        await async_power(self, self._action)
