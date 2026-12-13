"""The config flow."""

from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.habits_connect.config_flow import normalize_url
from custom_components.habits_connect.const import DOMAIN

from .common import UNIQUE_ID, URL, config_entry, token

REDIRECT = "https://my.home-assistant.io/redirect/oauth"
READ_WRITE = "habits-share:read habits-share:write"


@pytest.fixture(autouse=True)
def my_loaded(hass: HomeAssistant) -> None:
    hass.config.components.add("my")


def mock_server(
    aioclient_mock: AiohttpClientMocker,
    *,
    scope: str = "habits-share:read",
    account: str = "acc1",
    me_status: int = 200,
) -> None:
    aioclient_mock.post(f"{URL}/token", json=token(scope))
    aioclient_mock.get(
        f"{URL}/api/v1/me",
        status=me_status,
        json={"accountId": account} if me_status == 200 else {"error": "x", "message": "y"},
    )


async def authorize(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    result: ConfigFlowResult,
    scope: str,
) -> ConfigFlowResult:
    """Do what the browser does after the external step."""
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    url = urlsplit(result["url"])
    query = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == f"{URL}/authorize"
    assert query["client_id"] == ["home-assistant"]
    assert query["redirect_uri"] == [REDIRECT]
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == [scope]
    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT}
    )
    client = await hass_client_no_auth()
    response = await client.get(f"/auth/external/callback?code=abc&state={state}")
    assert response.status == 200
    return await hass.config_entries.flow.async_configure(result["flow_id"])


async def start(hass: HomeAssistant, **user_input: Any) -> ConfigFlowResult:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": URL, "allow_write": False, **user_input}
    )


@pytest.mark.usefixtures("current_request_with_host")
@pytest.mark.parametrize(("write", "scope"), [(False, "habits-share:read"), (True, READ_WRITE)])
async def test_setup(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    write: bool,
    scope: str,
) -> None:
    mock_server(aioclient_mock, scope=scope)
    result = await start(hass, url=f"{URL}/", allow_write=write)
    result = await authorize(hass, hass_client_no_auth, result, scope)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "habits.example.com"
    assert result["result"].unique_id == UNIQUE_ID
    assert result["data"]["url"] == URL
    # The token request proves the PKCE challenge and sends no secret.
    sent = aioclient_mock.mock_calls[0][2]
    assert sent["code_verifier"]
    assert "client_secret" not in sent


@pytest.mark.usefixtures("current_request_with_host")
@pytest.mark.parametrize(
    ("status", "reason"), [(401, "oauth_unauthorized"), (500, "cannot_connect")]
)
async def test_setup_tests_the_connection(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    reason: str,
) -> None:
    mock_server(aioclient_mock, me_status=status)
    result = await authorize(hass, hass_client_no_auth, await start(hass), "habits-share:read")
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, reason)


@pytest.mark.usefixtures("current_request_with_host")
async def test_account_only_once(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    config_entry().add_to_hass(hass)
    mock_server(aioclient_mock)
    result = await authorize(hass, hass_client_no_auth, await start(hass), "habits-share:read")
    assert result["reason"] == "already_configured"


async def test_invalid_url(hass: HomeAssistant) -> None:
    result = await start(hass, url="http://habits.example.com")
    assert result["errors"] == {"url": "invalid_url"}


async def test_needs_my(hass: HomeAssistant) -> None:
    hass.config.components.remove("my")
    result = await start(hass)
    assert result["reason"] == "my_required"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (" https://a.example/x/ ", "https://a.example/x"),
        ("http://localhost:3000", "http://localhost:3000"),
        ("http://a.example", None),
        ("https://user:pw@a.example", None),
        ("https://a.example/?q=1", None),
        ("a.example", None),
        ("https://[", None),
    ],
)
def test_normalize_url(value: str, expected: str | None) -> None:
    assert normalize_url(value) == expected


async def reauth(entry: MockConfigEntry, hass: HomeAssistant) -> ConfigFlowResult:
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    return await hass.config_entries.flow.async_configure(result["flow_id"], {})


@pytest.mark.usefixtures("current_request_with_host")
@pytest.mark.parametrize(
    ("account", "reason"), [("acc1", "reauth_successful"), ("other", "wrong_account")]
)
async def test_reauth(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    account: str,
    reason: str,
) -> None:
    entry = config_entry(scope=READ_WRITE)
    entry.add_to_hass(hass)
    mock_server(aioclient_mock, scope=READ_WRITE, account=account)
    result = await authorize(hass, hass_client_no_auth, await reauth(entry, hass), READ_WRITE)
    assert result["reason"] == reason


@pytest.mark.usefixtures("current_request_with_host")
async def test_reconfigure_adds_write(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    entry = config_entry()
    entry.add_to_hass(hass)
    mock_server(aioclient_mock, scope=READ_WRITE)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"allow_write": True}
    )
    result = await authorize(hass, hass_client_no_auth, result, READ_WRITE)
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["token"]["scope"] == READ_WRITE
