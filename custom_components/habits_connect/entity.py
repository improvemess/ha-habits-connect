"""One device per shared habit."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from improvemess_habits import Habit

from .const import DOMAIN
from .coordinator import HabitsCoordinator

# Statuses in which the values of a habit cannot be trusted.
UNREADABLE = {"error", "revoked", "stale-key"}


def device_identifier(account: str, share_id: str) -> tuple[str, str]:
    return (DOMAIN, f"{account}_{share_id}")


class HabitEntity(CoordinatorEntity[HabitsCoordinator]):
    """Base of the entities of one habit."""

    _attr_has_entity_name = True
    needs_readable_habit = True
    needs_joint_habit = False

    def __init__(
        self, coordinator: HabitsCoordinator, share_id: str, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self.share_id = share_id
        account = str(coordinator.config_entry.unique_id)
        habit = coordinator.data[share_id]
        self._attr_unique_id = f"{account}_{share_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={device_identifier(account, share_id)},
            name=habit.name or habit.label,
            manufacturer="Improvemess",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def habit(self) -> Habit:
        return self.coordinator.data[self.share_id]

    @property
    def available(self) -> bool:
        if not super().available or self.share_id not in self.coordinator.data:
            return False
        if self.needs_joint_habit and not self.habit.joint:
            return False
        return not self.needs_readable_habit or self.habit.status not in UNREADABLE
