"""Helpers for the tests."""

import time
from typing import Any

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.habits_connect.const import DOMAIN

URL = "https://habits.example.com"
UNIQUE_ID = "habits.example.com:acc1"


def token(scope: str = "habits-share:read", expires_in: int = 3600) -> dict[str, Any]:
    return {
        "access_token": "access",
        "refresh_token": "refresh",
        "token_type": "Bearer",
        "scope": scope,
        "expires_in": expires_in,
        "expires_at": time.time() + expires_in,
    }


def config_entry(**token_args: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=UNIQUE_ID,
        title="habits.example.com",
        data={"auth_implementation": DOMAIN, "url": URL, "token": token(**token_args)},
    )


def habit(share_id: str = "s1", **fields: Any) -> dict[str, Any]:
    """A habit as the API lists it."""
    return {
        "shareId": share_id,
        "label": "Run",
        "sharedBy": "Anna",
        "status": "active",
        "writable": True,
        "name": "Running",
        "kind": "YES_NO",
        "currentStatus": "YES",
        "currentStreakDays": 3,
        "completionRateLast30Days": 0.5,
        **fields,
    }
