"""Improvemess Habits, through habits-connect."""

from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SessionClient, implementation
from .coordinator import HabitsConnectConfigEntry, HabitsCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: HabitsConnectConfigEntry) -> bool:
    """Set up an account."""
    url = entry.data[CONF_URL]
    oauth = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation(hass, url))
    client = SessionClient(async_get_clientsession(hass), url, oauth)
    coordinator = HabitsCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HabitsConnectConfigEntry) -> bool:
    """Unload an account."""
    return True
