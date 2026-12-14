"""Devices and entities."""

from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .common import URL, config_entry, habit

HABITS = f"{URL}/api/v1/habits"


async def setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = config_entry(expires_in=86400)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def refresh(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    aioclient_mock: AiohttpClientMocker,
    habits: list[dict[str, Any]],
) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(HABITS, json={"habits": habits})
    freezer.tick(timedelta(minutes=5, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def state(hass: HomeAssistant, platform: str, key: str, share_id: str = "s1") -> str | None:
    unique_id = f"habits.example.com:acc1_{share_id}_{key}"
    entity_id = er.async_get(hass).async_get_entity_id(platform, "habits_connect", unique_id)
    if entity_id is None or (current := hass.states.get(entity_id)) is None:
        return None
    return current.state


def device_names(hass: HomeAssistant, entry: MockConfigEntry) -> list[str | None]:
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return sorted((device.name for device in devices), key=str)


async def test_values(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    today = dt_util.now().date().isoformat()
    aioclient_mock.get(HABITS, json={"habits": [habit(lastCheckInDate=today)]})
    await setup(hass)

    assert state(hass, "binary_sensor", "done_today") == "on"
    assert state(hass, "sensor", "current_streak") == "3"
    assert state(hass, "sensor", "completion_rate") == "50.0"
    assert state(hass, "sensor", "last_entry") == today
    assert state(hass, "sensor", "share_status") == "active"
    assert hass.states.get("binary_sensor.running_done_today") is not None


@pytest.mark.parametrize(
    ("fields", "days_ago", "expected"),
    [
        ({"currentStatus": "YES"}, 1, "off"),
        ({"currentStatus": "NO"}, 0, "off"),
        ({"currentStatus": "SKIP"}, 0, "off"),
        ({"currentStatus": "VALUE", "currentStreakDays": 1}, 0, "on"),
        ({"currentStatus": "VALUE", "currentStreakDays": 0}, 0, "off"),
        # A joint habit's day without an entry of the sharer.
        ({"currentStatus": "UNKNOWN", "todayState": "UNKNOWN", "joint": True}, 0, "off"),
    ],
)
async def test_done_today(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    fields: dict[str, Any],
    days_ago: int,
    expected: str,
) -> None:
    day = (dt_util.now().date() - timedelta(days=days_ago)).isoformat()
    aioclient_mock.get(HABITS, json={"habits": [habit(lastCheckInDate=day, **fields)]})
    await setup(hass)
    assert state(hass, "binary_sensor", "done_today") == expected


async def test_unreadable_habit(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(HABITS, json={"habits": [habit(status="stale-key", name=None)]})
    entry = await setup(hass)

    assert state(hass, "sensor", "current_streak") == "unavailable"
    assert state(hass, "sensor", "share_status") == "stale_key"
    assert device_names(hass, entry) == ["Run"]


async def test_habits_come_and_go(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    second = habit("s2", name="Reading")
    aioclient_mock.get(HABITS, json={"habits": [habit()]})
    entry = await setup(hass)

    await refresh(hass, freezer, aioclient_mock, [habit(), second])
    assert device_names(hass, entry) == ["Reading", "Running"]

    await refresh(hass, freezer, aioclient_mock, [second])
    assert device_names(hass, entry) == ["Reading"]
    assert state(hass, "sensor", "current_streak") is None

    await refresh(hass, freezer, aioclient_mock, [habit(), second])
    assert state(hass, "sensor", "current_streak") == "3"


def joint(**fields: Any) -> dict[str, Any]:
    return habit(joint=True, **fields)


async def test_joint_habit(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    today = dt_util.now().date().isoformat()
    # The other members are done, the sharer is not.
    aioclient_mock.get(
        HABITS,
        json={
            "habits": [
                joint(currentStatus="NONE", jointlyDoneToday=False, missingMembers=1),
            ]
        },
    )
    await setup(hass)
    assert state(hass, "binary_sensor", "done_today") == "off"
    assert state(hass, "binary_sensor", "jointly_done_today") == "off"
    assert state(hass, "sensor", "missing_members") == "1"
    assert hass.states.get("binary_sensor.running_jointly_done_today") is not None
    assert hass.states.get("sensor.running_missing_members") is not None

    done = joint(lastCheckInDate=today, jointlyDoneToday=True, missingMembers=0)
    await refresh(hass, freezer, aioclient_mock, [done])
    assert state(hass, "binary_sensor", "jointly_done_today") == "on"
    assert state(hass, "sensor", "missing_members") == "0"

    await refresh(hass, freezer, aioclient_mock, [joint()])
    assert state(hass, "binary_sensor", "jointly_done_today") == "unknown"
    assert state(hass, "sensor", "missing_members") == "unknown"

    await refresh(hass, freezer, aioclient_mock, [habit(joint=False)])
    assert state(hass, "binary_sensor", "jointly_done_today") == "unavailable"
    assert state(hass, "sensor", "missing_members") == "unavailable"


@pytest.mark.parametrize("fields", [{}, {"joint": False}])
async def test_only_joint_habits_get_joint_entities(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    fields: dict[str, Any],
) -> None:
    aioclient_mock.get(HABITS, json={"habits": [habit(**fields)]})
    await setup(hass)
    assert state(hass, "binary_sensor", "jointly_done_today") is None
    assert state(hass, "sensor", "missing_members") is None

    # It can turn into one, or only be readable later.
    await refresh(hass, freezer, aioclient_mock, [joint(jointlyDoneToday=True)])
    assert state(hass, "binary_sensor", "jointly_done_today") == "on"
