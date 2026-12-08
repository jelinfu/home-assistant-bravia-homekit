"""Coordinator for Bravia HomeKit."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import timedelta
import inspect
import logging
from typing import Any, Literal

from pybravia import (
    BraviaAuthError,
    BraviaClient,
    BraviaConnectionError,
    BraviaError,
    BraviaNotSupported,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PIN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_CLIENT_ID,
    CONF_NICKNAME,
    CONF_PSK,
    CONF_USE_PSK,
    DEFAULT_CLIENT_ID,
    DEFAULT_INFO_KEY_COMMAND,
    DEFAULT_NAME,
    DEFAULT_NICKNAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOUND_OUTPUT,
    DOMAIN,
    HOMEKIT_KEY_MAP,
    OPT_INCLUDE_APPS,
    OPT_INCLUDE_EXTERNAL_SOURCES,
    OPT_INFO_KEY_COMMAND,
    OPT_SCAN_INTERVAL,
    OPT_SOUND_OUTPUT,
)

_LOGGER = logging.getLogger(__name__)

# Refresh source/app catalogs periodically when TV is active (every ~5 minutes at 10s interval)
_SOURCE_REFRESH_POLL_MODULO = 30
_WAKE_RETRY_ATTEMPTS = 4
_WAKE_RETRY_DELAY_SECS = 1.5


@dataclass(frozen=True)
class SourceItem:
    """Normalized representation of a TV input source or installed application."""

    title: str
    uri: str
    kind: Literal["external", "app"]
    scheme: str = ""


class BraviaHomeKitCoordinator(DataUpdateCoordinator[None]):
    """Manages local communication and state for a Sony Bravia TV."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: BraviaClient,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = int(
            entry.options.get(OPT_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.data[CONF_HOST]}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.entry = entry

        self.is_on: bool = False
        self.volume_level: float | None = None
        self.is_volume_muted: bool | None = None
        self.max_volume: int = 100

        self.external_sources: dict[str, SourceItem] = {}
        self.app_sources: dict[str, SourceItem] = {}
        self.available_sources: dict[str, SourceItem] = {}
        self.current_source: str | None = None

        self._active_app_source: str | None = None
        self._play_paused_toggle: bool = False
        self._connected: bool = False
        self._poll_count: int = 0
        self._system_info: dict[str, str] = {}
        self._wake_retry_delay: float = _WAKE_RETRY_DELAY_SECS

        # Pre-populate configured sources immediately so HomeKit Bridge sees
        # the full source_list even if HA starts while the TV is powered off.
        self._rebuild_available_sources()

    @property
    def sound_output(self) -> str:
        """Return configured audio output target."""
        return str(self.entry.options.get(OPT_SOUND_OUTPUT, DEFAULT_SOUND_OUTPUT))

    @property
    def info_key_command(self) -> str:
        """Return Sony IRCC command mapped to HomeKit's information button."""
        return str(
            self.entry.options.get(OPT_INFO_KEY_COMMAND, DEFAULT_INFO_KEY_COMMAND)
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return shared Home Assistant device metadata for all entities."""
        mac = self.entry.data.get(CONF_MAC)
        name = (
            self._system_info.get("name")
            or self.entry.title
            or DEFAULT_NAME
        )
        info = DeviceInfo(
            identifiers={(DOMAIN, self.entry.unique_id or self.entry.entry_id)},
            manufacturer="Sony",
            name=name,
            model=self._system_info.get("model"),
            serial_number=self._system_info.get("serial"),
            sw_version=self._system_info.get("generation"),
        )
        if mac:
            info["connections"] = {(CONNECTION_NETWORK_MAC, mac)}
        return info

    async def _async_call_with_optional_target(
        self,
        func: Callable[..., Awaitable[Any]],
        *args: Any,
        target: str | None = None,
    ) -> Any:
        """Call a pybravia method, forwarding `target` only when accepted."""
        if target is not None:
            try:
                sig = inspect.signature(func)
                params = sig.parameters
                accepts_target = "target" in params or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
                )
            except (TypeError, ValueError):
                accepts_target = False
            if accepts_target:
                return await func(*args, target=target)
        return await func(*args)

    async def _async_ensure_connected(self) -> None:
        """Connect/authenticate with the TV if not yet connected in this session."""
        if self._connected:
            return

        use_psk = bool(self.entry.data.get(CONF_USE_PSK, False))
        try:
            if use_psk:
                await self.client.connect(psk=self.entry.data.get(CONF_PSK))
            else:
                await self.client.connect(
                    pin=self.entry.data.get(CONF_PIN),
                    clientid=self.entry.data.get(CONF_CLIENT_ID, DEFAULT_CLIENT_ID),
                    nickname=self.entry.data.get(CONF_NICKNAME, DEFAULT_NICKNAME),
                )
            self._connected = True
        except BraviaAuthError as err:
            self._connected = False
            raise ConfigEntryAuthFailed("Sony Bravia authentication failed") from err

    async def async_refresh_sources(self) -> None:
        """Fetch external inputs (HDMI/CEC) and installed apps from the TV."""
        await self._async_ensure_connected()

        discovered_external: dict[str, SourceItem] = {}
        seen_uris: set[str] = set()

        # 1. Standard external inputs (HDMI, Component, Video, etc.)
        try:
            ext_items = await self.client.get_external_status()
        except BraviaError as err:
            _LOGGER.debug("Failed to fetch external status: %s", err)
            ext_items = []

        self._collect_external_items(ext_items, discovered_external, seen_uris, "ext")

        # 2. CEC external inputs (often not listed in get_external_status on some models)
        try:
            cec_items = await self.client.get_content_list("extInput:cec")
        except BraviaError as err:
            _LOGGER.debug("CEC input list unavailable: %s", err)
            cec_items = []

        self._collect_external_items(
            cec_items, discovered_external, seen_uris, "extInput:cec"
        )

        # 3. Installed Android/Google TV applications
        discovered_apps: dict[str, SourceItem] = {}
        try:
            app_items = await self.client.get_app_list()
        except BraviaError as err:
            _LOGGER.debug("Failed to fetch app list: %s", err)
            app_items = []

        for item in app_items:
            uri = str(item.get("uri") or "").strip()
            raw_title = str(item.get("title") or "").strip()
            if not uri or not raw_title:
                continue
            display_name = self._unique_title(raw_title, discovered_apps, uri)
            discovered_apps[display_name] = SourceItem(
                title=display_name,
                uri=uri,
                kind="app",
                scheme="app",
            )

        self.external_sources = discovered_external
        self.app_sources = discovered_apps
        self._rebuild_available_sources()

    def _collect_external_items(
        self,
        items: list[dict[str, Any]],
        target_map: dict[str, SourceItem],
        seen_uris: set[str],
        default_scheme: str,
    ) -> None:
        """Normalize and append external input entries without duplicate URIs."""
        for item in items:
            uri = str(item.get("uri") or "").strip()
            if not uri or uri in seen_uris:
                continue
            label = str(item.get("label") or "").strip()
            title = str(item.get("title") or "").strip()
            base_name = label or title or uri
            if label and title and label != title and base_name in target_map:
                base_name = f"{label} ({title})"
            display_name = self._unique_title(base_name, target_map, uri)
            scheme = uri.split("?", 1)[0] if ":" in uri else default_scheme
            seen_uris.add(uri)
            target_map[display_name] = SourceItem(
                title=display_name,
                uri=uri,
                kind="external",
                scheme=scheme,
            )

    @staticmethod
    def _unique_title(
        candidate: str,
        existing: dict[str, SourceItem],
        fallback_suffix: str,
    ) -> str:
        """Ensure display names remain unique inside a source mapping."""
        if candidate not in existing:
            return candidate
        suffixed = f"{candidate} [{fallback_suffix}]"
        if suffixed not in existing:
            return suffixed
        idx = 2
        while f"{candidate} ({idx})" in existing:
            idx += 1
        return f"{candidate} ({idx})"

    def _rebuild_available_sources(self) -> None:
        """Build ordered `available_sources` from Options Flow selections."""
        merged: dict[str, SourceItem] = {}

        selected_ext = self.entry.options.get(OPT_INCLUDE_EXTERNAL_SOURCES)
        if selected_ext is None:
            for name, item in self.external_sources.items():
                merged[name] = item
        else:
            for name in selected_ext:
                if name in self.external_sources:
                    merged[name] = self.external_sources[name]
                else:
                    merged[name] = SourceItem(title=name, uri="", kind="external")

        selected_apps = self.entry.options.get(OPT_INCLUDE_APPS, [])
        for name in selected_apps:
            if name in merged:
                continue
            if name in self.app_sources:
                merged[name] = self.app_sources[name]
            else:
                merged[name] = SourceItem(
                    title=name, uri="", kind="app", scheme="app"
                )

        self.available_sources = merged
        if self._active_app_source and self._active_app_source not in merged:
            self._active_app_source = None

    async def _async_update_data(self) -> None:
        """Poll current power, volume, and active source from the Sony TV."""
        try:
            await self._async_ensure_connected()
            power_status = await self.client.get_power_status()
        except ConfigEntryAuthFailed:
            raise
        except BraviaConnectionError as err:
            # TVs on Wi-Fi/standby often close HTTP; keep entity available in OFF state
            _LOGGER.debug("Bravia TV unreachable (treating as off): %s", err)
            self._connected = False
            self._mark_tv_off()
            return
        except BraviaNotSupported as err:
            raise UpdateFailed(f"Unsupported Sony Bravia model: {err}") from err
        except BraviaError as err:
            self._connected = False
            raise UpdateFailed(f"Error communicating with Bravia TV: {err}") from err

        if power_status != "active":
            self._mark_tv_off()
            return

        self.is_on = True

        if not self._system_info:
            try:
                self._system_info = await self.client.get_system_info()
            except BraviaError as err:
                _LOGGER.debug("Failed to fetch system info: %s", err)

        if (
            not self.external_sources and not self.app_sources
        ) or (self._poll_count % _SOURCE_REFRESH_POLL_MODULO == 0):
            await self.async_refresh_sources()
        self._poll_count += 1

        await self._async_update_volume()
        await self._async_update_playing_source()

    def _mark_tv_off(self) -> None:
        """Reset transient active playback fields when TV enters standby."""
        self.is_on = False
        self.current_source = None
        self._active_app_source = None

    async def _async_update_volume(self) -> None:
        """Fetch and normalize volume & mute state for the configured sound output."""
        try:
            raw_volume = await self._async_call_with_optional_target(
                self.client.get_volume_info, target=self.sound_output
            )
        except BraviaError as err:
            _LOGGER.debug("Failed to fetch volume info: %s", err)
            return

        selected: dict[str, Any] | None = None
        if isinstance(raw_volume, list):
            for entry in raw_volume:
                if isinstance(entry, dict):
                    if entry.get("target") == self.sound_output:
                        selected = entry
                        break
                    if selected is None:
                        selected = entry
        elif isinstance(raw_volume, dict):
            selected = raw_volume

        if not selected:
            return

        max_vol = int(selected.get("maxVolume") or 100)
        if max_vol <= 0:
            max_vol = 100
        self.max_volume = max_vol

        if "volume" in selected and selected["volume"] is not None:
            level = float(selected["volume"]) / max_vol
            self.volume_level = max(0.0, min(1.0, level))

        if "mute" in selected and selected["mute"] is not None:
            self.is_volume_muted = bool(selected["mute"])

    async def _async_update_playing_source(self) -> None:
        """Resolve currently active source (external input or optimistic app)."""
        try:
            playing = await self.client.get_playing_info()
        except BraviaError as err:
            # Sony TVs frequently return an error when an Android TV app is active
            _LOGGER.debug("Playing info unavailable (likely inside an app): %s", err)
            playing = {}

        uri = str(playing.get("uri") or "").strip() if isinstance(playing, dict) else ""
        title = (
            str(playing.get("title") or "").strip() if isinstance(playing, dict) else ""
        )

        if uri:
            matched = self._find_source_by_uri(uri)
            if matched is not None:
                self._active_app_source = None
                self.current_source = matched
                return

        if self._active_app_source and self._active_app_source in self.available_sources:
            self.current_source = self._active_app_source
            return

        if title and title in self.available_sources:
            self.current_source = title
            return

        self.current_source = None

    def _find_source_by_uri(self, uri: str) -> str | None:
        """Match a playing content URI against exposed or discovered external sources."""
        for name, item in self.available_sources.items():
            if item.kind == "external" and item.uri == uri:
                return name
        for name, item in self.external_sources.items():
            if item.uri == uri and name in self.available_sources:
                return name
        return None

    async def async_turn_on(self) -> None:
        """Power on the TV (using WoL when available)."""
        if not self._connected:
            try:
                await self._async_ensure_connected()
            except BraviaConnectionError:
                # TV may be in deep standby; WoL packet in turn_on() can still wake it
                pass
        await self.client.turn_on()
        self.is_on = True
        self.async_set_updated_data(None)
        await self.async_request_refresh()

    async def async_turn_off(self) -> None:
        """Power off the TV."""
        await self._async_ensure_connected()
        await self.client.turn_off()
        self._mark_tv_off()
        self.async_set_updated_data(None)

    async def async_set_volume_level(self, volume: float) -> None:
        """Set absolute volume level (0.0 .. 1.0) on configured sound output."""
        await self._async_ensure_connected()
        clamped = max(0.0, min(1.0, float(volume)))
        raw_level = int(round(clamped * self.max_volume))
        await self._async_call_with_optional_target(
            self.client.volume_level, raw_level, target=self.sound_output
        )
        self.volume_level = clamped
        self.async_set_updated_data(None)

    async def async_volume_up(self) -> None:
        """Increase volume by 1 step."""
        await self._async_ensure_connected()
        await self._async_call_with_optional_target(
            self.client.volume_up, target=self.sound_output
        )
        await self.async_request_refresh()

    async def async_volume_down(self) -> None:
        """Decrease volume by 1 step."""
        await self._async_ensure_connected()
        await self._async_call_with_optional_target(
            self.client.volume_down, target=self.sound_output
        )
        await self.async_request_refresh()

    async def async_volume_mute(self, mute: bool) -> None:
        """Set mute state."""
        await self._async_ensure_connected()
        await self.client.volume_mute(mute)
        self.is_volume_muted = mute
        self.async_set_updated_data(None)

    async def async_select_source(self, source_name: str) -> None:
        """Switch to a selected HDMI/CEC input or launch a selected Android App."""
        item = self.available_sources.get(source_name)
        if item is None:
            _LOGGER.warning("Requested unknown source %r", source_name)
            return

        woke_from_off = not self.is_on
        if woke_from_off:
            await self.client.turn_on()
            self.is_on = True

        await self._async_ensure_connected_for_wake(woke_from_off)

        if not item.uri:
            await self.async_refresh_sources()
            item = self.available_sources.get(source_name)
            if item is None or not item.uri:
                _LOGGER.warning(
                    "Unable to resolve URI for configured source %r", source_name
                )
                return

        if item.kind == "app":
            await self.client.set_active_app(item.uri)
            self._active_app_source = source_name
        else:
            await self.client.set_play_content(item.uri)
            self._active_app_source = None

        self.current_source = source_name
        self.async_set_updated_data(None)

    async def _async_ensure_connected_for_wake(self, woke_from_off: bool) -> None:
        """Connect to the TV, allowing brief WoL warmup retries if just powered on."""
        attempts = _WAKE_RETRY_ATTEMPTS if woke_from_off else 1
        for attempt in range(attempts):
            try:
                await self._async_ensure_connected()
                return
            except BraviaConnectionError:
                if attempt == attempts - 1:
                    raise
                self._connected = False
                if self._wake_retry_delay > 0:
                    await asyncio.sleep(self._wake_retry_delay)

    async def async_send_command(
        self,
        commands: Iterable[str],
        num_repeats: int = 1,
    ) -> None:
        """Send one or more Sony IRCC remote commands."""
        await self._async_ensure_connected()
        repeats = max(1, int(num_repeats))
        command_list = list(commands)
        for _ in range(repeats):
            for cmd in command_list:
                await self.client.send_command(cmd)

    async def async_handle_homekit_key(self, key_name: str) -> None:
        """Translate a HomeKit TV remote key press into a Sony IRCC command."""
        if key_name == "information":
            ircc = self.info_key_command
        elif key_name == "play_pause":
            ircc = "Play" if self._play_paused_toggle else "Pause"
            self._play_paused_toggle = not self._play_paused_toggle
        else:
            ircc = HOMEKIT_KEY_MAP.get(key_name)

        if not ircc:
            _LOGGER.debug("Ignoring unmapped HomeKit remote key: %s", key_name)
            return

        try:
            await self.async_send_command([ircc])
        except BraviaError as err:
            _LOGGER.warning(
                "Failed to send Sony IRCC command %s for HomeKit key %s: %s",
                ircc,
                key_name,
                err,
            )
