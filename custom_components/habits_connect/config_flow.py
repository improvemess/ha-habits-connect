"""Setup, reauthentication and reconfiguration, all over OAuth with PKCE."""

import logging
from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_RECONFIGURE, ConfigFlowResult
from homeassistant.const import CONF_URL
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from improvemess_habits import AuthenticationError, HabitsConnectError
from yarl import URL

from .api import TokenClient, implementation
from .const import CONF_ALLOW_WRITE, DEFAULT_URL, DOMAIN, SCOPE_READ, SCOPE_WRITE

_LOGGER = logging.getLogger(__name__)
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def normalize_url(value: str) -> str | None:
    """The base URL without a trailing slash, or None if tokens may not be sent there."""
    try:
        url = URL(value.strip())
    except ValueError:
        return None
    if url.host is None or url.user or url.password or url.query_string or url.fragment:
        return None
    if url.scheme != "https" and not (url.scheme == "http" and url.host in _LOOPBACK):
        return None
    return str(url).rstrip("/")


class HabitsConnectFlowHandler(config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN):
    """Handle a config flow."""

    DOMAIN = DOMAIN
    VERSION = 1

    def __init__(self) -> None:
        super().__init__()
        self._url = DEFAULT_URL
        self._allow_write = False

    @property
    def logger(self) -> logging.Logger:
        return _LOGGER

    @property
    def extra_authorize_data(self) -> dict[str, str]:
        scopes = [SCOPE_READ] + ([SCOPE_WRITE] if self._allow_write else [])
        return {"scope": " ".join(scopes)}

    async def _async_authorize(self) -> ConfigFlowResult:
        # The server only redirects to My Home Assistant.
        if "my" not in self.hass.config.components:
            return self.async_abort(reason="my_required")
        self.flow_impl = implementation(self.hass, self._url)
        return await self.async_step_auth()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._allow_write = user_input[CONF_ALLOW_WRITE]
            if url := normalize_url(user_input[CONF_URL]):
                self._url = url
                return await self._async_authorize()
            errors[CONF_URL] = "invalid_url"
        schema = vol.Schema(
            {
                vol.Required(CONF_URL, default=DEFAULT_URL): str,
                vol.Required(CONF_ALLOW_WRITE, default=False): bool,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._url = entry_data[CONF_URL]
        self._allow_write = SCOPE_WRITE in entry_data["token"].get("scope", "").split()
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self._async_authorize()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            self._url = entry.data[CONF_URL]
            self._allow_write = user_input[CONF_ALLOW_WRITE]
            return await self._async_authorize()
        granted = SCOPE_WRITE in entry.data["token"].get("scope", "").split()
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema({vol.Required(CONF_ALLOW_WRITE, default=granted): bool}),
        )

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        client = TokenClient(
            async_get_clientsession(self.hass), self._url, data["token"]["access_token"]
        )
        try:
            account_id = await client.async_get_account_id()
        except AuthenticationError:
            return self.async_abort(reason="oauth_unauthorized")
        except HabitsConnectError as err:
            _LOGGER.error("Could not reach habits-connect: %s", err)
            return self.async_abort(reason="cannot_connect")

        host = URL(self._url).host_port_subcomponent or self._url
        await self.async_set_unique_id(f"{host}:{account_id}")
        data = {**data, CONF_URL: self._url}

        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
            self._abort_if_unique_id_mismatch(reason="wrong_account")
            entry = (
                self._get_reauth_entry()
                if self.source == SOURCE_REAUTH
                else self._get_reconfigure_entry()
            )
            return self.async_update_reload_and_abort(entry, data_updates=data)

        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=host, data=data)
