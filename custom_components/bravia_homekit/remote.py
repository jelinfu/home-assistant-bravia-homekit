"""Remote platform for Bravia HomeKit."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import RemoteEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_NUM_REPEATS
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import BraviaHomeKitCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Bravia HomeKit remote entity."""
    coordinator: BraviaHomeKitCoordinator = entry.runtime_data
    async_add_entities([BraviaHomeKitRemote(coordinator)])


class BraviaHomeKitRemote(
    CoordinatorEntity[BraviaHomeKitCoordinator], RemoteEntity
):
    """Sony Bravia IRCC remote entity for HA automations and dashboards."""

    _attr_has_entity_name = True
    _attr_name = "Remote"

    def __init__(self, coordinator: BraviaHomeKitCoordinator) -> None:
        """Initialize the remote entity."""
        super().__init__(coordinator)
        unique_base = coordinator.entry.unique_id or coordinator.entry.entry_id
        self._attr_unique_id = f"{unique_base}_remote"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info shared with the media player entity."""
        return self.coordinator.device_info

    @property
    def is_on(self) -> bool:
        """Return true if the TV is powered on."""
        return self.coordinator.is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the TV on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the TV off."""
        await self.coordinator.async_turn_off()

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """Send Sony IRCC commands to the TV."""
        num_repeats = int(kwargs.get(ATTR_NUM_REPEATS, 1))
        await self.coordinator.async_send_command(command, num_repeats=num_repeats)
