"""Keeps devices and entities in step with the habits that are shared."""

from collections.abc import Callable, Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from improvemess_habits import Habit

from .coordinator import HabitsConnectConfigEntry, HabitsCoordinator
from .entity import device_identifier


@callback
def add_per_habit(
    entry: HabitsConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[[HabitsCoordinator, str], Iterable[Entity]],
    wanted: Callable[[Habit], bool] = lambda habit: True,
) -> None:
    """Add entities for every wanted habit, now and whenever one appears."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def update() -> None:
        new = {share_id for share_id, habit in coordinator.data.items() if wanted(habit)} - known
        # Forgotten habits are added again if they are shared again.
        known.intersection_update(coordinator.data)
        known.update(new)
        if new:
            async_add_entities(
                entity for share_id in new for entity in create(coordinator, share_id)
            )

    entry.async_on_unload(coordinator.async_add_listener(update))
    update()


@callback
def remove_stale_devices(hass: HomeAssistant, entry: HabitsConnectConfigEntry) -> None:
    """Remove the devices of habits that are not listed any more."""
    registry = dr.async_get(hass)
    account = str(entry.unique_id)
    current = {device_identifier(account, share_id) for share_id in entry.runtime_data.data}
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not device.identifiers & current:
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)
