"""The action set_entry."""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.habits_connect.const import DOMAIN

from .common import URL, config_entry, habit

HABITS = f"{URL}/api/v1/habits"
ENTRIES = f"{HABITS}/s1/entries"
WRITE = "habits-share:read habits-share:write"


async def setup(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    scope: str = WRITE,
    **fields: Any,
) -> tuple[MockConfigEntry, str]:
    aioclient_mock.get(HABITS, json={"habits": [habit(**fields)]})
    entry = config_entry(scope=scope, expires_in=86400)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return entry, device.id


async def call(hass: HomeAssistant, device_id: str, **data: Any) -> Any:
    return await hass.services.async_call(
        DOMAIN,
        "set_entry",
        {"device_id": device_id, **data},
        blocking=True,
        return_response=True,
    )


async def test_sends_an_entry(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    _, device = await setup(hass, aioclient_mock)
    aioclient_mock.post(ENTRIES, status=202, json={"requestId": "r1", "status": "pending"})

    assert await call(hass, device, done=True) == {"request_id": "r1", "status": "pending"}
    assert aioclient_mock.mock_calls[-1][2] == {
        "date": dt_util.now().date().isoformat(),
        "mode": "set",
        "done": True,
    }

    await call(
        hass,
        device,
        date="2026-12-01",
        duration={"hours": 1, "minutes": 30},
        time_of_day="07:05:00",
        request_id="r1",
    )
    assert aioclient_mock.mock_calls[-1][2] == {
        "date": "2026-12-01",
        "mode": "set",
        "durationMinutes": 90,
        "timeOfDay": "07:05",
        "requestId": "r1",
    }


@pytest.mark.parametrize(
    ("scope", "writable", "data", "key"),
    [
        (WRITE, True, {}, "no_value"),
        ("habits-share:read", True, {"done": True}, "no_write_access"),
        (WRITE, False, {"done": True}, "not_writable"),
    ],
)
async def test_checks_before_sending(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    scope: str,
    writable: bool,
    data: dict[str, Any],
    key: str,
) -> None:
    _, device = await setup(hass, aioclient_mock, scope, writable=writable)
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, device, **data)
    assert error.value.translation_key == key
    assert aioclient_mock.call_count == 1


async def test_unknown_device_and_unloaded_account(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry, device = await setup(hass, aioclient_mock)
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, "nothing", done=True)
    assert error.value.translation_key == "unknown_device"

    await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, device, done=True)
    assert error.value.translation_key == "not_loaded"


@pytest.mark.parametrize(
    ("status", "body", "key"),
    [
        (502, {"error": "not_confirmed", "message": "m", "requestId": "r7"}, "not_confirmed"),
        (403, {"error": "not_allowed", "message": "m"}, "refused"),
        (401, {"error": "invalid_token"}, "auth_failed"),
        (200, {}, "cannot_connect"),
    ],
)
async def test_server_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    body: dict[str, str],
    key: str,
) -> None:
    _, device = await setup(hass, aioclient_mock)
    if status == 200:
        aioclient_mock.post(ENTRIES, text="<html>")
    else:
        aioclient_mock.post(ENTRIES, status=status, json=body)
    with pytest.raises(HomeAssistantError) as error:
        await call(hass, device, amount=2, mode="add")
    assert error.value.translation_key == key
    if key == "not_confirmed":
        assert error.value.translation_placeholders == {"request_id": "r7"}
