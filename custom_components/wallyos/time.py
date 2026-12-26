"""Bedtime and wake-up time."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_BEDTIME, DEFAULT_WAKEUP
from .coordinator import WirePodConfigEntry
from .entity import WirePodSettingEntity, async_setup_setting_entities, section

PARALLEL_UPDATES = 1


def _has_sleep_times(settings: dict) -> bool:
    return bool(section(settings, "sleep_times").get("available"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WirePodConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add bedtime and wake-up time for every robot that has a bedtime."""
    async_setup_setting_entities(
        entry,
        async_add_entities,
        {
            "bedtime": (_has_sleep_times, SleepTime),
            "wakeup": (_has_sleep_times, SleepTime),
        },
    )


def _parse(value: str | None) -> time | None:
    try:
        hour, minute = (value or "").split(":")
        return time(int(hour), int(minute))
    except ValueError:
        return None


class SleepTime(WirePodSettingEntity, TimeEntity):
    """When he goes to sleep or wakes up; unknown while no bedtime is set."""

    @property
    def native_value(self) -> time | None:
        """The time."""
        key = self._attr_translation_key or ""
        return _parse(section(self.settings, "sleep_times").get(key))

    async def async_set_value(self, value: time) -> None:
        """Change it; the other time stays (22:00 to 07:00 if there was none)."""
        times = section(self.settings, "sleep_times")
        new = {
            "bedtime": times.get("bedtime") or DEFAULT_BEDTIME,
            "wakeup": times.get("wakeup") or DEFAULT_WAKEUP,
        }
        new[self._attr_translation_key or ""] = value.strftime("%H:%M")
        await self.async_save(sleep_times=new)
