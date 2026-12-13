"""The library client with Home Assistant's OAuth tokens."""

from aiohttp import ClientSession
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from improvemess_habits import HabitsConnectClient

from .const import CLIENT_ID, DOMAIN


def implementation(
    hass: HomeAssistant, url: str
) -> config_entry_oauth2_flow.LocalOAuth2ImplementationWithPkce:
    """The OAuth client of one habits-connect instance."""
    return config_entry_oauth2_flow.LocalOAuth2ImplementationWithPkce(
        hass, DOMAIN, CLIENT_ID, f"{url}/authorize", f"{url}/token"
    )


class TokenClient(HabitsConnectClient):
    """With a token just received, for the config flow."""

    def __init__(self, session: ClientSession, url: str, access_token: str) -> None:
        super().__init__(session, url)
        self._access_token = access_token

    async def async_get_access_token(self) -> str:
        return self._access_token


class SessionClient(HabitsConnectClient):
    """With the tokens of a config entry, refreshed as needed."""

    def __init__(
        self,
        session: ClientSession,
        url: str,
        oauth: config_entry_oauth2_flow.OAuth2Session,
    ) -> None:
        super().__init__(session, url)
        self._oauth = oauth

    async def async_get_access_token(self) -> str:
        await self._oauth.async_ensure_token_valid()
        return str(self._oauth.token["access_token"])
