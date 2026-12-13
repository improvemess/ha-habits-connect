"""Setup, unload and the errors of the coordinator."""

from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .common import URL, config_entry, habit, token

HABITS = f"{URL}/api/v1/habits"


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def reauth_started(hass: HomeAssistant) -> bool:
    return any(
        f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress()
    )


async def test_setup_and_unload(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(HABITS, json={"habits": [habit()]})
    entry = config_entry()
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert list(entry.runtime_data.data) == ["s1"]
    # The server is told which day it is here.
    assert "today" in aioclient_mock.mock_calls[0][1].query

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_expired_token_is_refreshed(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(f"{URL}/token", json={**token(), "access_token": "new"})
    aioclient_mock.get(HABITS, json={"habits": []})
    entry = config_entry(expires_in=-10)
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert aioclient_mock.mock_calls[1][3]["Authorization"] == "Bearer new"


@pytest.mark.parametrize(
    ("status", "code", "state", "reauth"),
    [
        (401, "invalid_token", ConfigEntryState.SETUP_ERROR, True),
        (409, "vault_unreadable", ConfigEntryState.SETUP_ERROR, True),
        (429, "rate_limited", ConfigEntryState.SETUP_RETRY, False),
        (502, "unreachable", ConfigEntryState.SETUP_RETRY, False),
    ],
)
async def test_api_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    code: str,
    state: ConfigEntryState,
    reauth: bool,
) -> None:
    aioclient_mock.get(HABITS, status=status, json={"error": code, "message": "no"})
    entry = config_entry()
    await setup(hass, entry)
    assert entry.state is state
    assert reauth_started(hass) is reauth


@pytest.mark.parametrize(
    ("status", "state", "reauth"),
    [
        (400, ConfigEntryState.SETUP_ERROR, True),
        (500, ConfigEntryState.SETUP_RETRY, False),
    ],
)
async def test_refresh_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    state: ConfigEntryState,
    reauth: bool,
) -> None:
    aioclient_mock.post(f"{URL}/token", status=status, json={"error": "invalid_grant"})
    entry = config_entry(expires_in=-10)
    await setup(hass, entry)
    assert entry.state is state
    assert reauth_started(hass) is reauth


async def test_failures_are_logged_once(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    aioclient_mock.get(HABITS, json={"habits": [habit()]})
    entry = config_entry(expires_in=86400)
    await setup(hass, entry)
    # Without a listener (the entities) nothing is polled.
    entry.runtime_data.async_add_listener(lambda: None)

    aioclient_mock.clear_requests()
    aioclient_mock.get(HABITS, status=500, json={})
    for _ in range(3):
        freezer.tick(timedelta(minutes=5, seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    assert not entry.runtime_data.last_update_success
    errors: list[Any] = [r for r in caplog.records if "Error fetching" in r.getMessage()]
    assert len(errors) == 1
