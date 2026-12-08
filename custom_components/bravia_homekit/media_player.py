"""Media player platform for Bravia HomeKit."""

from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED
from .coordinator import BraviaHomeKitCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Bravia HomeKit media player entity."""
    coordinator: BraviaHomeKitCoordinator = entry.runtime_data
    async_add_entities([BraviaHomeKitMediaPlayer(coordinator)])


class BraviaHomeKitMediaPlayer(
    CoordinatorEntity[BraviaHomeKitCoordinator], MediaPlayerEntity
):
    """Sony Bravia TV media player tailored for HomeKit Television Accessory."""

    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
    )

    def __init__(self, coordinator: BraviaHomeKitCoordinator) -> None:
        """Initialize the media player entity."""
        super().__init__(coordinator)
        unique_base = coordinator.entry.unique_id or coordinator.entry.entry_id
        self._attr_unique_id = f"{unique_base}_media_player"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info shared with the remote entity."""
        return self.coordinator.device_info

    @property
    def state(self) -> MediaPlayerState:
        """Return current TV power state."""
        return MediaPlayerState.ON if self.coordinator.is_on else MediaPlayerState.OFF

    @property
    def volume_level(self) -> float | None:
        """Return volume level of the TV (0..1)."""
        return self.coordinator.volume_level

    @property
    def is_volume_muted(self) -> bool | None:
        """Return boolean if volume is currently muted."""
        return self.coordinator.is_volume_muted

    @property
    def source(self) -> str | None:
        """Return currently active HDMI/CEC input or launched App."""
        return self.coordinator.current_source

    @property
    def source_list(self) -> list[str]:
        """Return unified list of exposed HDMI/CEC inputs and selected Apps."""
        return list(self.coordinator.available_sources.keys())

    async def async_added_to_hass(self) -> None:
        """Subscribe to HomeKit TV remote key events when added to Home Assistant."""
        await super().async_added_to_hass()
        unsub = self.hass.bus.async_listen(
            EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED,
            self._handle_homekit_remote_key,
        )
        self.async_on_remove(unsub)

    @callback
    def _handle_homekit_remote_key(self, event: Event) -> None:
        """Forward HomeKit remote key presses targeted at this TV entity."""
        data: dict[str, Any] = event.data or {}
        if data.get("entity_id") != self.entity_id:
            return
        key_name = data.get("key_name")
        if not key_name:
            return
        self.hass.async_create_task(
            self.coordinator.async_handle_homekit_key(str(key_name))
        )

    async def async_turn_on(self) -> None:
        """Turn the TV on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self) -> None:
        """Turn the TV off."""
        await self.coordinator.async_turn_off()

    async def async_set_volume_level(self, volume: float) -> None:
        """Set volume level, range 0..1."""
        await self.coordinator.async_set_volume_level(volume)

    async def async_volume_up(self) -> None:
        """Turn volume up."""
        await self.coordinator.async_volume_up()

    async def async_volume_down(self) -> None:
        """Turn volume down."""
        await self.coordinator.async_volume_down()

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute the TV."""
        await self.coordinator.async_volume_mute(mute)

    async def async_select_source(self, source: str) -> None:
        """Select HDMI/CEC input or launch an application."""
        await self.coordinator.async_select_source(source)

    async def async_media_play(self) -> None:
        """Send play IRCC command."""
        await self.coordinator.async_send_command(["Play"])

    async def async_media_pause(self) -> None:
        """Send pause IRCC command."""
        await self.coordinator.async_send_command(["Pause"])

    async def async_media_play_pause(self) -> None:
        """Send play/pause IRCC command."""
        await self.coordinator.async_handle_homekit_key("play_pause")

    async def async_media_stop(self) -> None:
        """Send stop IRCC command."""
        await self.coordinator.async_send_command(["Stop"])

    async def async_media_next_track(self) -> None:
        """Send next track IRCC command."""
        await self.coordinator.async_send_command(["Next"])

    async def async_media_previous_track(self) -> None:
        """Send previous track IRCC command."""
        await self.coordinator.async_send_command(["Prev"])
