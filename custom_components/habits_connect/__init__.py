"""Improvemess Habits, through habits-connect."""

from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import SessionClient, implementation
from .const import DOMAIN
from .coordinator import HabitsConnectConfigEntry, HabitsCoordinator
from .devices import remove_stale_devices
from .services import async_setup_services

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions, whether an account is loaded or not."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HabitsConnectConfigEntry) -> bool:
    """Set up an account."""
    url = entry.data[CONF_URL]
    oauth = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation(hass, url))
    client = SessionClient(async_get_clientsession(hass), url, oauth)
    coordinator = HabitsCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def remove_stale() -> None:
        if coordinator.last_update_success:
            remove_stale_devices(hass, entry)

    remove_stale()
    entry.async_on_unload(coordinator.async_add_listener(remove_stale))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HabitsConnectConfigEntry) -> bool:
    """Unload an account."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
