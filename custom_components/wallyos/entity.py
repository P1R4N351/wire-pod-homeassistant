"""Base entities: one device per robot."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import WirePodError
from .const import DOMAIN
from .coordinator import WirePodConfigEntry, WirePodCoordinator


class WirePodEntity(CoordinatorEntity[WirePodCoordinator]):
    """An entity that belongs to one robot."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: WirePodCoordinator, serial: str, key: str) -> None:
        """Set up the entity."""
        super().__init__(coordinator)
        self.serial = serial
        self._attr_unique_id = f"{serial}_{key}"
        self._attr_translation_key = key
        robot = coordinator.data.robots.get(serial, {})
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=robot.get("name") or f"Vector {serial[-4:].upper()}",
            manufacturer="Anki / Digital Dream Labs",
            model="Vector",
            serial_number=serial,
            sw_version=robot.get("version") or None,
            configuration_url=coordinator.robot_page(serial),
        )

    @property
    def robot(self) -> dict[str, Any]:
        """The robot as wire-pod lists it."""
        return self.coordinator.data.robots.get(self.serial, {})

    @property
    def robot_state(self) -> dict[str, Any]:
        """The robot's sensor state."""
        return self.coordinator.data.state.get(self.serial, {})

    @property
    def available(self) -> bool:
        """Available while wire-pod answers and knows the robot."""
        return super().available and self.serial in self.coordinator.data.robots


# when a robot has a setting: True for the settings wire-pod reports for it
type SettingCheck = Callable[[dict[str, Any]], bool]


def section(settings: dict[str, Any], name: str) -> dict[str, Any]:
    """One part of a robot's settings ({} when missing)."""
    value = settings.get(name)
    return value if isinstance(value, dict) else {}


class WirePodSettingEntity(WirePodEntity):
    """A WallyOS setting that wire-pod keeps; read from wire-pod, never from the robot."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: WirePodCoordinator,
        serial: str,
        key: str,
        has_setting: SettingCheck,
    ) -> None:
        """Set up the entity."""
        super().__init__(coordinator, serial, key)
        self._has_setting = has_setting

    @property
    def settings(self) -> dict[str, Any]:
        """All of the robot's settings, as wire-pod last sent them."""
        return self.coordinator.data.settings.get(self.serial, {})

    @property
    def available(self) -> bool:
        """Available while wire-pod lists the setting for this robot."""
        return super().available and self._has_setting(self.settings)

    async def async_save(self, **values: Any) -> None:
        """Change settings on the robot through wire-pod."""
        try:
            settings = await self.coordinator.client.set_settings(self.serial, **values)
        except WirePodError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="setting_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self.store_settings(settings)

    @callback
    def store_settings(self, settings: Any) -> None:
        """Keep the settings wire-pod answered with."""
        if isinstance(settings, dict) and settings:
            self.coordinator.data.settings[self.serial] = settings
            self.coordinator.async_set_updated_data(self.coordinator.data)


type SettingEntityFactory = Callable[
    [WirePodCoordinator, str, str, SettingCheck], Entity
]


@callback
def async_setup_setting_entities(
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    kinds: Mapping[str, tuple[SettingCheck, SettingEntityFactory]],
) -> None:
    """Add each setting's entity once a robot reports that setting, now and later."""
    coordinator = entry.runtime_data
    known: set[tuple[str, str]] = set()

    @callback
    def add_new() -> None:
        new: list[Entity] = []
        for serial, settings in coordinator.data.settings.items():
            for key, (has_setting, factory) in kinds.items():
                if (serial, key) in known or not has_setting(settings):
                    continue
                known.add((serial, key))
                new.append(factory(coordinator, serial, key, has_setting))
        if new:
            async_add_entities(new)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))
