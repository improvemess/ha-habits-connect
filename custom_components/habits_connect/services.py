"""The action that asks the owner's phone to record a day."""

from datetime import timedelta
from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import (
    HomeAssistantError,
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from improvemess_habits import (
    ApiError,
    AuthenticationError,
    HabitsConnectError,
    VaultUnreadableError,
)

from .const import DOMAIN, SCOPE_WRITE
from .coordinator import HabitsConnectConfigEntry

SERVICE_SET_ENTRY = "set_entry"
VALUES = ("done", "amount", "duration", "time_of_day")

SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional("date"): cv.date,
        vol.Optional("done"): cv.boolean,
        vol.Optional("amount"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1_000_000)),
        vol.Optional("duration"): cv.positive_time_period,
        vol.Optional("time_of_day"): cv.time,
        vol.Optional("mode", default="set"): vol.In(["set", "add"]),
        vol.Optional("request_id"): cv.string,
    }
)


def _invalid(key: str) -> ServiceValidationError:
    return ServiceValidationError(translation_domain=DOMAIN, translation_key=key)


def _target(hass: HomeAssistant, device_id: str) -> tuple[HabitsConnectConfigEntry, str]:
    """The account and share id behind a device."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        raise _invalid("unknown_device")
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id not in device.config_entries:
            continue
        if entry.state is not ConfigEntryState.LOADED:
            raise _invalid("not_loaded")
        prefix = f"{entry.unique_id}_"
        for domain, identifier in device.identifiers:
            share_id = identifier.removeprefix(prefix)
            if domain == DOMAIN and share_id in entry.runtime_data.data:
                return entry, share_id
    raise _invalid("unknown_device")


async def _async_set_entry(call: ServiceCall) -> ServiceResponse:
    entry, share_id = _target(call.hass, call.data[ATTR_DEVICE_ID])
    if not any(key in call.data for key in VALUES):
        raise _invalid("no_value")
    if SCOPE_WRITE not in entry.data["token"].get("scope", "").split():
        raise _invalid("no_write_access")
    coordinator = entry.runtime_data
    if not coordinator.data[share_id].writable:
        raise _invalid("not_writable")

    duration: timedelta | None = call.data.get("duration")
    time_of_day = call.data.get("time_of_day")
    try:
        result = await coordinator.client.async_set_entry(
            share_id,
            call.data.get("date") or dt_util.now().date(),
            done=call.data.get("done"),
            amount=call.data.get("amount"),
            duration_minutes=None if duration is None else duration.total_seconds() / 60,
            time_of_day=None if time_of_day is None else time_of_day.strftime("%H:%M"),
            mode=call.data["mode"],
            request_id=call.data.get("request_id"),
        )
    except (AuthenticationError, VaultUnreadableError) as err:
        entry.async_start_reauth(call.hass)
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="auth_failed") from err
    except ApiError as err:
        if err.code == "not_confirmed" and err.request_id:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_confirmed",
                translation_placeholders={"request_id": err.request_id},
            ) from err
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="refused",
            translation_placeholders={"reason": err.message or err.code},
        ) from err
    except (HabitsConnectError, OAuth2TokenRequestError, OAuth2TokenRequestConnectionError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err

    response: dict[str, Any] = {"request_id": result.request_id, "status": result.status}
    if result.reason is not None:
        response["reason"] = result.reason
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ENTRY,
        _async_set_entry,
        schema=SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
