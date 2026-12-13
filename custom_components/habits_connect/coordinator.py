"""One request every few minutes for all habits of an account."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestError,
    OAuth2TokenRequestReauthError,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from improvemess_habits import (
    AuthenticationError,
    Habit,
    HabitsConnectClient,
    HabitsConnectError,
    RateLimitError,
    VaultUnreadableError,
)

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# The server allows 300 requests per 15 minutes; a phone syncs about every 15 minutes.
UPDATE_INTERVAL = timedelta(minutes=5)

type HabitsConnectConfigEntry = ConfigEntry[HabitsCoordinator]


class HabitsCoordinator(DataUpdateCoordinator[dict[str, Habit]]):
    """The shared habits by share id."""

    config_entry: HabitsConnectConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: HabitsConnectConfigEntry,
        client: HabitsConnectClient,
    ) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Habit]:
        try:
            habits = await self.client.async_list_habits(today=dt_util.now().date())
        except (AuthenticationError, VaultUnreadableError, OAuth2TokenRequestReauthError) as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except RateLimitError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                retry_after=err.retry_after,
            ) from err
        except (
            HabitsConnectError,
            OAuth2TokenRequestError,
            OAuth2TokenRequestConnectionError,
        ) as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="cannot_connect") from err
        return {habit.share_id: habit for habit in habits}
