"""WallyOS version and Update now.

Install starts the download on the robot. He keeps going while it downloads; once it is ready, Install again
restarts him to finish (the new version is used after a restart).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WirePodError
from .button import async_power
from .const import DOMAIN
from .coordinator import WirePodConfigEntry
from .entity import WirePodSettingEntity, async_setup_setting_entities, section

PARALLEL_UPDATES = 1


def _has_version(settings: dict[str, Any]) -> bool:
    return bool(section(settings, "update").get("version"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the WallyOS update for every robot that reports its WallyOS version."""
    async_setup_setting_entities(
        entry, async_add_entities, {"firmware": (_has_version, WallyOSUpdate)}
    )


class WallyOSUpdate(WirePodSettingEntity, UpdateEntity):
    """The robot's WallyOS version and the newest release (wire-pod reads GitHub hourly)."""

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_title = "WallyOS"

    @property
    def _update(self) -> dict[str, Any]:
        return section(self.settings, "update")

    @property
    def supported_features(self) -> UpdateEntityFeature:
        """Install and progress from WallyOS 1.3.7; older robots update by themselves overnight."""
        if self._update.get("available"):
            return UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
        return UpdateEntityFeature(0)

    @property
    def installed_version(self) -> str | None:
        """What the robot runs."""
        return self._update.get("version") or None

    @property
    def latest_version(self) -> str | None:
        """The newest release (the installed one until wire-pod has read it)."""
        return self._update.get("latest") or self.installed_version

    @property
    def release_url(self) -> str | None:
        """The release page."""
        return self._update.get("latest_url") or None

    @property
    def release_summary(self) -> str | None:
        """What the robot reports about the update."""
        state, detail = self._update.get("state"), self._update.get("detail")
        if state == "ready":
            return "Downloaded. Install restarts the robot to finish."
        if state == "blocked":
            return f"The robot can't update right now ({detail})."[:255]
        if state == "error":
            return f"The last try failed: {detail}"[:255]
        return None

    @property
    def in_progress(self) -> bool:
        """While the robot looks for or downloads the update."""
        return self._update.get("state") in ("checking", "downloading")

    @property
    def update_percentage(self) -> int | None:
        """Download progress."""
        if self._update.get("state") == "downloading":
            return self._update.get("percent")
        return None

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Start the update, or restart to finish it once it is downloaded."""
        if self._update.get("state") == "ready":
            await async_power(self, "restart")
            return
        try:
            update = await self.coordinator.client.update(self.serial)
        except WirePodError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        if isinstance(update, dict) and update:
            self.store_settings({**self.settings, "update": update})
