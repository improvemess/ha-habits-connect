"""Whether a habit is done today, by the sharer and by every member of a joint habit."""

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import HabitsConnectConfigEntry
from .devices import add_per_habit
from .entity import HabitEntity

PARALLEL_UPDATES = 0

DONE_TODAY = BinarySensorEntityDescription(key="done_today", translation_key="done_today")
JOINTLY_DONE_TODAY = BinarySensorEntityDescription(
    key="jointly_done_today", translation_key="jointly_done_today"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HabitsConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    add_per_habit(
        entry,
        async_add_entities,
        lambda coordinator, share_id: [DoneToday(coordinator, share_id, DONE_TODAY)],
    )
    add_per_habit(
        entry,
        async_add_entities,
        lambda coordinator, share_id: [JointlyDoneToday(coordinator, share_id, JOINTLY_DONE_TODAY)],
        wanted=lambda habit: habit.joint is True,
    )


class DoneToday(HabitEntity, BinarySensorEntity):
    """On if today's entry is a success."""

    @property
    def is_on(self) -> bool:
        habit = self.habit
        if habit.last_check_in_date != dt_util.now().date():
            return False
        if habit.current_status == "VALUE":
            # The list has no value; a value above 0 today is what gives a streak.
            return bool(habit.current_streak_days)
        return habit.current_status == "YES"


class JointlyDoneToday(HabitEntity, BinarySensorEntity):
    """On if every member did the joint habit. Unknown without a result."""

    needs_joint_habit = True

    @property
    def is_on(self) -> bool | None:
        return self.habit.jointly_done_today
