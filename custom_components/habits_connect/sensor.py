"""Streak, completion rate, last entry and share status of a habit."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from improvemess_habits import Habit

from .coordinator import HabitsConnectConfigEntry, HabitsCoordinator
from .devices import add_per_habit
from .entity import HabitEntity

PARALLEL_UPDATES = 0

STATUSES = ["active", "inactive", "ended", "error", "revoked", "stale_key"]


@dataclass(frozen=True, kw_only=True)
class HabitSensorDescription(SensorEntityDescription):
    """A sensor and how to read its value."""

    value: Callable[[Habit], int | float | str | date | None]
    needs_readable_habit: bool = True


def _rate(habit: Habit) -> float | None:
    rate = habit.completion_rate_last_30_days
    return None if rate is None else round(rate * 100, 1)


def _status(habit: Habit) -> str | None:
    status = (habit.status or "").replace("-", "_")
    return status if status in STATUSES else None


SENSORS = (
    HabitSensorDescription(
        key="current_streak",
        translation_key="current_streak",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda habit: habit.current_streak_days,
    ),
    HabitSensorDescription(
        key="completion_rate",
        translation_key="completion_rate",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=_rate,
    ),
    HabitSensorDescription(
        key="last_entry",
        translation_key="last_entry",
        device_class=SensorDeviceClass.DATE,
        value=lambda habit: habit.last_check_in_date,
    ),
    HabitSensorDescription(
        key="share_status",
        translation_key="share_status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUSES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=_status,
        needs_readable_habit=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HabitsConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    add_per_habit(
        entry,
        async_add_entities,
        lambda coordinator, share_id: [
            HabitSensor(coordinator, share_id, description) for description in SENSORS
        ],
    )


class HabitSensor(HabitEntity, SensorEntity):
    """One value of a habit."""

    entity_description: HabitSensorDescription

    def __init__(
        self, coordinator: HabitsCoordinator, share_id: str, description: HabitSensorDescription
    ) -> None:
        super().__init__(coordinator, share_id, description)
        self.needs_readable_habit = description.needs_readable_habit

    @property
    def native_value(self) -> int | float | str | date | None:
        return self.entity_description.value(self.habit)
