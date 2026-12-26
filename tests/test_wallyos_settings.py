"""Habitat, styles, bedtime, scan lines, face overlay, restart, power off and the WallyOS update."""

from __future__ import annotations

from copy import deepcopy
from datetime import time
from typing import Any
from unittest.mock import MagicMock

import pytest

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.number import (
    ATTR_VALUE,
    DOMAIN as NUMBER_DOMAIN,
    SERVICE_SET_VALUE,
)
from homeassistant.components.select import (
    ATTR_OPTION,
    DOMAIN as SELECT_DOMAIN,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.components.time import (
    ATTR_TIME,
    DOMAIN as TIME_DOMAIN,
    SERVICE_SET_VALUE as TIME_SET_VALUE,
)
from homeassistant.components.update import (
    ATTR_IN_PROGRESS,
    ATTR_INSTALLED_VERSION,
    ATTR_LATEST_VERSION,
    ATTR_UPDATE_PERCENTAGE,
    DOMAIN as UPDATE_DOMAIN,
    SERVICE_INSTALL,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.wallyos.api import WirePodError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import SERIAL, settings

PREFIX = "vector_a1b2"


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def answer(client: MagicMock, change: dict[str, Any]) -> dict[str, Any]:
    """Make wire-pod answer with settings that include a change."""
    new = settings()
    for part, values in change.items():
        if isinstance(values, dict):
            new[part] = {**new[part], **values}
        else:
            new[part] = values
    client.settings.side_effect = lambda serial: deepcopy(new)
    client.set_settings.return_value = deepcopy(new)
    return new


async def test_entities_and_states(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Every setting the robot reports gets an entity."""
    await setup(hass, config_entry)
    assert hass.states.get(f"select.{PREFIX}_scan_lines").state == "normal"
    overlay = hass.states.get(f"select.{PREFIX}_face_overlay")
    assert overlay.state == "None"
    # no picture uploaded: "My picture" isn't offered
    assert overlay.attributes["options"] == ["None", "Frog"]
    assert hass.states.get(f"number.{PREFIX}_face_overlay_opacity").state == "80"
    assert hass.states.get(f"switch.{PREFIX}_habitat_mode").state == STATE_OFF
    assert hass.states.get(f"switch.{PREFIX}_viccyware_style").state == STATE_ON
    assert hass.states.get(f"switch.{PREFIX}_wallyos_style").state == STATE_ON
    assert hass.states.get(f"switch.{PREFIX}_test_features").state == STATE_OFF
    assert hass.states.get(f"switch.{PREFIX}_bedtime").state == STATE_OFF
    assert hass.states.get(f"time.{PREFIX}_bedtime").state == STATE_UNKNOWN
    assert hass.states.get(f"time.{PREFIX}_wake_up_time").state == STATE_UNKNOWN
    assert hass.states.get(f"button.{PREFIX}_restart") is not None
    assert hass.states.get(f"button.{PREFIX}_power_off") is not None
    update = hass.states.get(f"update.{PREFIX}_wallyos")
    assert update.state == STATE_OFF
    assert update.attributes[ATTR_INSTALLED_VERSION] == "1.3.7"
    assert update.attributes[ATTR_LATEST_VERSION] == "1.3.7"


async def test_older_robot_gets_no_new_entities(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A robot without these settings (or without WallyOS) gets none of them."""
    old = settings()
    for part in ("habitat", "styles", "sleep_times", "power"):
        old[part] = {**old[part], "available": False}
    old["styles"]["options"] = []
    old["face"] = {
        **old["face"],
        "scanlines_available": False,
        "overlay_available": False,
    }
    old["update"] = {**old["update"], "available": False}
    mock_client.settings.side_effect = lambda serial: deepcopy(old)
    await setup(hass, config_entry)
    for entity_id in (
        f"select.{PREFIX}_scan_lines",
        f"select.{PREFIX}_face_overlay",
        f"number.{PREFIX}_face_overlay_opacity",
        f"switch.{PREFIX}_habitat_mode",
        f"switch.{PREFIX}_viccyware_style",
        f"switch.{PREFIX}_bedtime",
        f"time.{PREFIX}_bedtime",
        f"button.{PREFIX}_restart",
        f"button.{PREFIX}_power_off",
    ):
        assert hass.states.get(entity_id) is None, entity_id
    # the version still shows, without Install (he updates by himself overnight)
    update = hass.states.get(f"update.{PREFIX}_wallyos")
    assert update.attributes["supported_features"] == 0


async def test_selects_and_number(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Scan lines, overlay and opacity go to wire-pod."""
    await setup(hass, config_entry)
    answer(mock_client, {"face": {"scanlines": "faint"}})
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: f"select.{PREFIX}_scan_lines", ATTR_OPTION: "faint"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, scanlines="faint")
    assert hass.states.get(f"select.{PREFIX}_scan_lines").state == "faint"

    answer(mock_client, {"face": {"overlay": "frog"}})
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: f"select.{PREFIX}_face_overlay", ATTR_OPTION: "Frog"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, face_overlay="frog")
    assert hass.states.get(f"select.{PREFIX}_face_overlay").state == "Frog"

    answer(mock_client, {"face": {"overlay_opacity": 55}})
    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: f"number.{PREFIX}_face_overlay_opacity", ATTR_VALUE: 55},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, face_overlay_opacity=55)
    assert hass.states.get(f"number.{PREFIX}_face_overlay_opacity").state == "55"


async def test_custom_overlay_once_uploaded(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Your own picture is offered once it is uploaded on wire-pod."""
    answer(mock_client, {"face": {"custom_image": True}})
    await setup(hass, config_entry)
    options = hass.states.get(f"select.{PREFIX}_face_overlay").attributes["options"]
    assert options == ["None", "Frog", "My picture"]


async def test_switches(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Habitat, styles and test features."""
    await setup(hass, config_entry)
    answer(mock_client, {"habitat": {"value": "on"}})
    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: f"switch.{PREFIX}_habitat_mode"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, habitat="on")
    assert hass.states.get(f"switch.{PREFIX}_habitat_mode").state == STATE_ON

    answer(mock_client, {"styles": {"value": ["wireos", "wallyos"]}})
    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: f"switch.{PREFIX}_viccyware_style"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, styles=["wireos", "wallyos"])
    assert hass.states.get(f"switch.{PREFIX}_viccyware_style").state == STATE_OFF
    assert hass.states.get(f"switch.{PREFIX}_wallyos_style").state == STATE_ON

    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: f"switch.{PREFIX}_viccyware_style"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(
        SERIAL, styles=["wireos", "wallyos", "viccyware"]
    )

    answer(mock_client, {"test_features": True})
    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: f"switch.{PREFIX}_test_features"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(SERIAL, test_features=True)
    assert hass.states.get(f"switch.{PREFIX}_test_features").state == STATE_ON

    mock_client.set_settings.side_effect = WirePodError("robot offline")
    with pytest.raises(HomeAssistantError, match="robot offline"):
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: f"switch.{PREFIX}_habitat_mode"},
            blocking=True,
        )


async def test_bedtime(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Bedtime and wake-up time; the switch turns the bedtime on and off."""
    await setup(hass, config_entry)
    answer(mock_client, {"sleep_times": {"bedtime": "21:30", "wakeup": "07:00"}})
    await hass.services.async_call(
        TIME_DOMAIN,
        TIME_SET_VALUE,
        {ATTR_ENTITY_ID: f"time.{PREFIX}_bedtime", ATTR_TIME: time(21, 30)},
        blocking=True,
    )
    # no wake-up time yet: 07:00
    mock_client.set_settings.assert_awaited_with(
        SERIAL, sleep_times={"bedtime": "21:30", "wakeup": "07:00"}
    )
    assert hass.states.get(f"time.{PREFIX}_bedtime").state == "21:30:00"
    assert hass.states.get(f"time.{PREFIX}_wake_up_time").state == "07:00:00"
    assert hass.states.get(f"switch.{PREFIX}_bedtime").state == STATE_ON

    answer(mock_client, {"sleep_times": {"bedtime": "21:30", "wakeup": "06:45"}})
    await hass.services.async_call(
        TIME_DOMAIN,
        TIME_SET_VALUE,
        {ATTR_ENTITY_ID: f"time.{PREFIX}_wake_up_time", ATTR_TIME: time(6, 45)},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(
        SERIAL, sleep_times={"bedtime": "21:30", "wakeup": "06:45"}
    )

    answer(mock_client, {"sleep_times": {"bedtime": "", "wakeup": ""}})
    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: f"switch.{PREFIX}_bedtime"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(
        SERIAL, sleep_times={"bedtime": "", "wakeup": ""}
    )
    assert hass.states.get(f"time.{PREFIX}_bedtime").state == STATE_UNKNOWN

    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: f"switch.{PREFIX}_bedtime"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_with(
        SERIAL, sleep_times={"bedtime": "22:00", "wakeup": "07:00"}
    )


async def test_restart_and_power_off(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The buttons ask wire-pod to restart or power off the robot."""
    await setup(hass, config_entry)
    assert (
        hass.states.get(f"button.{PREFIX}_restart").attributes["device_class"]
        == "restart"
    )
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: f"button.{PREFIX}_restart"},
        blocking=True,
    )
    mock_client.power.assert_awaited_with(SERIAL, "restart")
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: f"button.{PREFIX}_power_off"},
        blocking=True,
    )
    mock_client.power.assert_awaited_with(SERIAL, "power_off")
    mock_client.power.side_effect = WirePodError("robot offline")
    with pytest.raises(HomeAssistantError, match="robot offline"):
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: f"button.{PREFIX}_restart"},
            blocking=True,
        )


async def test_update(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A newer release: Install starts it, progress shows, Install again restarts to finish."""
    newer = {"latest": "1.3.8", "newer": True}
    answer(mock_client, {"update": newer})
    await setup(hass, config_entry)
    entity_id = f"update.{PREFIX}_wallyos"
    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_LATEST_VERSION] == "1.3.8"

    mock_client.update.side_effect = None
    mock_client.update.return_value = {
        **settings()["update"],
        **newer,
        "state": "downloading",
        "percent": 12,
    }
    await hass.services.async_call(
        UPDATE_DOMAIN, SERVICE_INSTALL, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_client.update.assert_awaited_once_with(SERIAL)
    mock_client.power.assert_not_awaited()
    state = hass.states.get(entity_id)
    assert state.attributes[ATTR_IN_PROGRESS] is True
    assert state.attributes[ATTR_UPDATE_PERCENTAGE] == 12

    # the robot reports it is ready (pushed by wire-pod)
    ready = answer(mock_client, {"update": {**newer, "state": "ready"}})
    mock_client.events.queue.put_nowait(
        ("settings", {"serial": SERIAL, "settings": ready})
    )
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state.attributes[ATTR_IN_PROGRESS] is False
    assert "restarts" in state.attributes["release_summary"]
    await hass.services.async_call(
        UPDATE_DOMAIN, SERVICE_INSTALL, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    mock_client.power.assert_awaited_once_with(SERIAL, "restart")
    assert mock_client.update.await_count == 1

    mock_client.update.side_effect = WirePodError("needs WallyOS 1.3.7")
    answer(mock_client, {"update": {**newer, "state": "idle"}})
    mock_client.events.queue.put_nowait(
        (
            "settings",
            {
                "serial": SERIAL,
                "settings": settings() | {"update": {**settings()["update"], **newer}},
            },
        )
    )
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError, match="1.3.7"):
        await hass.services.async_call(
            UPDATE_DOMAIN, SERVICE_INSTALL, {ATTR_ENTITY_ID: entity_id}, blocking=True
        )
