"""Unit tests for the Bravia HomeKit custom integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import Enum
import json
from pathlib import Path
import sys
import types
from typing import Any, Callable, Generic, TypeVar
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
INTEGRATION_DIR = ROOT_DIR / "custom_components" / "bravia_homekit"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _install_stubs() -> None:
    """Install lightweight Home Assistant, voluptuous, and pybravia stubs for local testing."""
    # --- voluptuous stub ---
    if "voluptuous" not in sys.modules:
        vol_mod = types.ModuleType("voluptuous")

        class Schema:
            def __init__(self, schema: Any) -> None:
                self.schema = schema

            def __call__(self, data: Any) -> Any:
                return data

        def _marker(key: Any, default: Any = None) -> Any:
            return key

        vol_mod.Schema = Schema
        vol_mod.Required = _marker
        vol_mod.Optional = _marker
        sys.modules["voluptuous"] = vol_mod

    # --- pybravia stub ---
    pybravia_mod = types.ModuleType("pybravia")

    class BraviaError(Exception):
        pass

    class BraviaAuthError(BraviaError):
        pass

    class BraviaConnectionError(BraviaError):
        pass

    class BraviaNotSupported(BraviaError):
        pass

    class StubBraviaClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    pybravia_mod.BraviaClient = StubBraviaClient
    pybravia_mod.BraviaError = BraviaError
    pybravia_mod.BraviaAuthError = BraviaAuthError
    pybravia_mod.BraviaConnectionError = BraviaConnectionError
    pybravia_mod.BraviaNotSupported = BraviaNotSupported
    sys.modules["pybravia"] = pybravia_mod

    # --- homeassistant package tree ---
    ha_mod = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha_mod

    # homeassistant.const
    const_mod = types.ModuleType("homeassistant.const")

    class Platform(str, Enum):
        MEDIA_PLAYER = "media_player"
        REMOTE = "remote"

    const_mod.Platform = Platform
    const_mod.CONF_HOST = "host"
    const_mod.CONF_MAC = "mac"
    const_mod.CONF_PIN = "pin"
    sys.modules["homeassistant.const"] = const_mod

    # homeassistant.core
    core_mod = types.ModuleType("homeassistant.core")

    class Event:
        def __init__(self, event_type: str, data: dict[str, Any] | None = None) -> None:
            self.event_type = event_type
            self.data = data or {}

    class EventBus:
        def __init__(self) -> None:
            self._listeners: dict[str, list[Callable[[Event], None]]] = {}

        def async_listen(
            self, event_type: str, listener: Callable[[Event], None]
        ) -> Callable[[], None]:
            self._listeners.setdefault(event_type, []).append(listener)

            def _unsub() -> None:
                if listener in self._listeners.get(event_type, []):
                    self._listeners[event_type].remove(listener)

            return _unsub

        def fire(self, event_type: str, data: dict[str, Any] | None = None) -> None:
            event = Event(event_type, data)
            for listener in list(self._listeners.get(event_type, [])):
                listener(event)

    class HomeAssistant:
        def __init__(self) -> None:
            self.bus = EventBus()
            self._tasks: list[asyncio.Task[Any]] = []

        def async_create_task(self, coro: Any) -> asyncio.Task[Any]:
            task = asyncio.create_task(coro)
            self._tasks.append(task)
            return task

        async def async_block_till_done(self) -> None:
            if self._tasks:
                pending = [t for t in self._tasks if not t.done()]
                if pending:
                    await asyncio.gather(*pending)

    def callback(func: Any) -> Any:
        return func

    core_mod.Event = Event
    core_mod.HomeAssistant = HomeAssistant
    core_mod.callback = callback
    sys.modules["homeassistant.core"] = core_mod

    # homeassistant.exceptions
    exc_mod = types.ModuleType("homeassistant.exceptions")

    class ConfigEntryAuthFailed(Exception):
        pass

    exc_mod.ConfigEntryAuthFailed = ConfigEntryAuthFailed
    sys.modules["homeassistant.exceptions"] = exc_mod

    # homeassistant.config_entries
    ce_mod = types.ModuleType("homeassistant.config_entries")

    @dataclass
    class ConfigEntry:
        entry_id: str = "entry_1"
        unique_id: str | None = "aa:bb:cc:dd:ee:ff"
        title: str = "SONY TV"
        data: dict[str, Any] = None  # type: ignore[assignment]
        options: dict[str, Any] = None  # type: ignore[assignment]
        runtime_data: Any = None

        def __post_init__(self) -> None:
            if self.data is None:
                self.data = {}
            if self.options is None:
                self.options = {}

        def async_on_unload(self, func: Any) -> None:
            pass

        def add_update_listener(self, func: Any) -> Any:
            return func

    class ConfigFlow:
        def __init_subclass__(cls, **kwargs: Any) -> None:
            pass

        def __init__(self) -> None:
            self.hass: Any = None
            self.context: dict[str, Any] = {}
            self._unique_id: str | None = None

        async def async_set_unique_id(self, unique_id: str) -> None:
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self, updates: Any = None) -> None:
            pass

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

        def _get_reauth_entry(self) -> ConfigEntry:
            return ConfigEntry()

        def async_update_reload_and_abort(self, entry: Any, **kwargs: Any) -> dict[str, Any]:
            return {"type": "abort", "reason": "reauth_successful", **kwargs}

    class OptionsFlow:
        config_entry: ConfigEntry

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

    ce_mod.ConfigEntry = ConfigEntry
    ce_mod.ConfigFlow = ConfigFlow
    ce_mod.ConfigFlowResult = dict
    ce_mod.OptionsFlow = OptionsFlow
    sys.modules["homeassistant.config_entries"] = ce_mod

    # homeassistant.helpers.*
    helpers_mod = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers_mod

    aiohttp_mod = types.ModuleType("homeassistant.helpers.aiohttp_client")
    aiohttp_mod.async_get_clientsession = lambda hass: None
    sys.modules["homeassistant.helpers.aiohttp_client"] = aiohttp_mod

    dr_mod = types.ModuleType("homeassistant.helpers.device_registry")
    dr_mod.CONNECTION_NETWORK_MAC = "mac"
    dr_mod.DeviceInfo = dict
    dr_mod.format_mac = lambda mac: mac.lower().replace("-", ":")
    sys.modules["homeassistant.helpers.device_registry"] = dr_mod

    ep_mod = types.ModuleType("homeassistant.helpers.entity_platform")
    ep_mod.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ep_mod

    sel_mod = types.ModuleType("homeassistant.helpers.selector")

    class _StubSelector:
        def __init__(self, config: Any = None) -> None:
            self.config = config

    sel_mod.NumberSelector = _StubSelector
    sel_mod.NumberSelectorConfig = lambda **kw: kw
    sel_mod.NumberSelectorMode = types.SimpleNamespace(BOX="box")
    sel_mod.SelectOptionDict = dict
    sel_mod.SelectSelector = _StubSelector
    sel_mod.SelectSelectorConfig = lambda **kw: kw
    sel_mod.SelectSelectorMode = types.SimpleNamespace(DROPDOWN="dropdown")
    sys.modules["homeassistant.helpers.selector"] = sel_mod

    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")
    T = TypeVar("T")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator(Generic[T]):
        def __init__(
            self,
            hass: HomeAssistant,
            logger: Any,
            *,
            name: str,
            update_interval: Any = None,
        ) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data: Any = None
            self.refresh_count = 0

        async def async_config_entry_first_refresh(self) -> None:
            await self._async_update_data()

        async def _async_update_data(self) -> Any:
            return None

        async def async_request_refresh(self) -> None:
            self.refresh_count += 1
            await self._async_update_data()

        def async_set_updated_data(self, data: Any) -> None:
            self.data = data

    class CoordinatorEntity(Generic[T]):
        def __init__(self, coordinator: T) -> None:
            self.coordinator = coordinator
            self.hass: HomeAssistant = getattr(coordinator, "hass", None)  # type: ignore[assignment]
            self.entity_id: str = ""
            self._remove_callbacks: list[Callable[[], None]] = []

        async def async_added_to_hass(self) -> None:
            pass

        def async_on_remove(self, func: Callable[[], None]) -> None:
            self._remove_callbacks.append(func)

        def remove(self) -> None:
            for cb in self._remove_callbacks:
                cb()
            self._remove_callbacks.clear()

    uc_mod.DataUpdateCoordinator = DataUpdateCoordinator
    uc_mod.CoordinatorEntity = CoordinatorEntity
    uc_mod.UpdateFailed = UpdateFailed
    sys.modules["homeassistant.helpers.update_coordinator"] = uc_mod

    # homeassistant.components.*
    comp_mod = types.ModuleType("homeassistant.components")
    sys.modules["homeassistant.components"] = comp_mod

    diag_mod = types.ModuleType("homeassistant.components.diagnostics")
    diag_mod.async_redact_data = lambda data, to_redact: {
        k: ("**REDACTED**" if k in to_redact else v) for k, v in data.items()
    }
    sys.modules["homeassistant.components.diagnostics"] = diag_mod

    mp_mod = types.ModuleType("homeassistant.components.media_player")

    class MediaPlayerDeviceClass(str, Enum):
        TV = "tv"

    class MediaPlayerState(str, Enum):
        ON = "on"
        OFF = "off"

    class MediaPlayerEntityFeature:
        PAUSE = 1
        PLAY = 2
        STOP = 4
        NEXT_TRACK = 8
        PREVIOUS_TRACK = 16
        VOLUME_SET = 32
        VOLUME_MUTE = 64
        VOLUME_STEP = 128
        TURN_ON = 256
        TURN_OFF = 512
        SELECT_SOURCE = 1024

    class MediaPlayerEntity:
        pass

    mp_mod.MediaPlayerDeviceClass = MediaPlayerDeviceClass
    mp_mod.MediaPlayerEntity = MediaPlayerEntity
    mp_mod.MediaPlayerEntityFeature = MediaPlayerEntityFeature
    mp_mod.MediaPlayerState = MediaPlayerState
    sys.modules["homeassistant.components.media_player"] = mp_mod

    remote_mod = types.ModuleType("homeassistant.components.remote")

    class RemoteEntity:
        pass

    remote_mod.ATTR_NUM_REPEATS = "num_repeats"
    remote_mod.RemoteEntity = RemoteEntity
    sys.modules["homeassistant.components.remote"] = remote_mod


_install_stubs()

from homeassistant.config_entries import ConfigEntry  # noqa: E402
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PIN  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from pybravia import BraviaAuthError, BraviaConnectionError  # noqa: E402

from custom_components.bravia_homekit import config_flow as config_flow_mod  # noqa: E402
from custom_components.bravia_homekit.config_flow import (  # noqa: E402
    BraviaHomeKitConfigFlow,
    BraviaHomeKitOptionsFlow,
    _merge_options,
)
from custom_components.bravia_homekit.const import (  # noqa: E402
    CONF_PSK,
    CONF_USE_PSK,
    EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED,
    OPT_INCLUDE_APPS,
    OPT_INCLUDE_EXTERNAL_SOURCES,
    OPT_INFO_KEY_COMMAND,
    OPT_SOUND_OUTPUT,
)
from custom_components.bravia_homekit.coordinator import (  # noqa: E402
    BraviaHomeKitCoordinator,
)
from custom_components.bravia_homekit.diagnostics import (  # noqa: E402
    async_get_config_entry_diagnostics,
)
from custom_components.bravia_homekit.media_player import (  # noqa: E402
    BraviaHomeKitMediaPlayer,
)
from custom_components.bravia_homekit.remote import (  # noqa: E402
    BraviaHomeKitRemote,
)


class FakeBraviaClient:
    """In-memory mock of pybravia.BraviaClient for deterministic unit tests."""

    def __init__(self) -> None:
        self.power_status = "active"
        self.playing_info: dict[str, Any] = {"uri": "extInput:hdmi?port=1", "title": "HDMI 1"}
        self.volume_entries: list[dict[str, Any]] = [
            {"target": "speaker", "volume": 25, "mute": False, "maxVolume": 100},
            {"target": "audioSystem", "volume": 40, "mute": True, "maxVolume": 100},
        ]
        self.external_items: list[dict[str, Any]] = [
            {"uri": "extInput:hdmi?port=1", "title": "HDMI 1", "label": "Apple TV"},
            {"uri": "extInput:hdmi?port=2", "title": "HDMI 2", "label": ""},
        ]
        self.cec_items: list[dict[str, Any]] = [
            {"uri": "extInput:cec?type=player&port=1", "title": "PS5"},
        ]
        self.app_items: list[dict[str, Any]] = [
            {"title": "SmartTube", "uri": "com.sony.dtv.smarttube"},
            {"title": "Netflix", "uri": "com.sony.dtv.netflix"},
            {"title": "电视家", "uri": "com.sony.dtv.dianshijia"},
            {"title": "System Settings", "uri": "com.sony.dtv.settings"},
        ]
        self.system_info: dict[str, str] = {
            "name": "SONY TV",
            "model": "XR-65A80J",
            "serial": "SN12345",
            "macAddr": "AA:BB:CC:DD:EE:FF",
            "generation": "1.0",
        }
        self.calls: list[tuple[str, Any]] = []
        self.unreachable: bool = False

    async def connect(self, **kwargs: Any) -> None:
        self.calls.append(("connect", kwargs))
        if self.unreachable:
            raise BraviaConnectionError("unreachable")

    async def disconnect(self) -> None:
        self.calls.append(("disconnect", None))

    async def get_power_status(self) -> str:
        if self.unreachable:
            raise BraviaConnectionError("unreachable")
        return self.power_status

    async def get_system_info(self) -> dict[str, str]:
        return dict(self.system_info)

    async def get_external_status(self) -> list[dict[str, Any]]:
        return list(self.external_items)

    async def get_content_list(self, source: str) -> list[dict[str, Any]]:
        if source == "extInput:cec":
            return list(self.cec_items)
        return []

    async def get_app_list(self) -> list[dict[str, Any]]:
        return list(self.app_items)

    async def get_volume_info(self, target: str = "speaker") -> dict[str, Any]:
        self.calls.append(("get_volume_info", target))
        for item in self.volume_entries:
            if item.get("target") == target:
                return dict(item)
        return dict(self.volume_entries[0])

    async def get_playing_info(self) -> dict[str, Any]:
        return dict(self.playing_info)

    async def turn_on(self) -> bool:
        self.calls.append(("turn_on", None))
        self.power_status = "active"
        self.unreachable = False
        return True

    async def turn_off(self) -> bool:
        self.calls.append(("turn_off", None))
        self.power_status = "standby"
        return True

    async def volume_level(self, level: int | str, target: str = "speaker") -> bool:
        self.calls.append(("volume_level", (level, target)))
        return True

    async def volume_up(self, step: int = 1, **kwargs: str) -> bool:
        self.calls.append(("volume_up", (step, kwargs)))
        return True

    async def volume_down(self, step: int = 1, **kwargs: str) -> bool:
        self.calls.append(("volume_down", (step, kwargs)))
        return True

    async def volume_mute(self, mute: bool | None = None) -> bool:
        self.calls.append(("volume_mute", mute))
        return True

    async def set_active_app(self, uri: str) -> bool:
        self.calls.append(("set_active_app", uri))
        return True

    async def set_play_content(self, uri: str) -> bool:
        self.calls.append(("set_play_content", uri))
        return True

    async def send_command(self, command: str) -> bool:
        self.calls.append(("send_command", command))
        return True


class BraviaHomeKitTests(unittest.IsolatedAsyncioTestCase):
    """Test suite for Bravia HomeKit coordinator, entities, options, and metadata."""

    def _make_entry(self, options: dict[str, Any] | None = None) -> ConfigEntry:
        return ConfigEntry(
            entry_id="test_entry",
            unique_id="aa:bb:cc:dd:ee:ff",
            title="SONY TV",
            data={
                CONF_HOST: "192.168.180.159",
                CONF_MAC: "aa:bb:cc:dd:ee:ff",
                CONF_USE_PSK: True,
                CONF_PSK: "test-psk",
            },
            options=options or {},
        )

    async def test_source_discovery_and_default_filtering(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry()
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]

        await coord.async_config_entry_first_refresh()

        self.assertTrue(coord.is_on)
        self.assertEqual(
            list(coord.external_sources.keys()),
            ["Apple TV", "HDMI 2", "PS5"],
        )
        self.assertEqual(
            list(coord.app_sources.keys()),
            ["SmartTube", "Netflix", "电视家", "System Settings"],
        )
        # Default (before options configured): all external inputs, zero apps
        self.assertEqual(
            list(coord.available_sources.keys()),
            ["Apple TV", "HDMI 2", "PS5"],
        )
        self.assertEqual(coord.current_source, "Apple TV")

    async def test_options_filtering_and_order_preservation(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry(
            options={
                OPT_INCLUDE_EXTERNAL_SOURCES: ["HDMI 2", "Apple TV"],
                OPT_INCLUDE_APPS: ["电视家", "SmartTube", "Netflix"],
            }
        )
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]

        await coord.async_config_entry_first_refresh()

        self.assertEqual(
            list(coord.available_sources.keys()),
            ["HDMI 2", "Apple TV", "电视家", "SmartTube", "Netflix"],
        )
        self.assertNotIn("System Settings", coord.available_sources)
        self.assertNotIn("PS5", coord.available_sources)

    async def test_source_selection_routes_hdmi_and_apps_with_optimistic_state(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry(
            options={
                OPT_INCLUDE_EXTERNAL_SOURCES: ["Apple TV", "HDMI 2"],
                OPT_INCLUDE_APPS: ["SmartTube", "Netflix", "电视家"],
            }
        )
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        await coord.async_config_entry_first_refresh()

        # Select an Android app -> set_active_app + optimistic source retained even if playing_info empty
        await coord.async_select_source("SmartTube")
        self.assertIn(("set_active_app", "com.sony.dtv.smarttube"), client.calls)
        self.assertEqual(coord.current_source, "SmartTube")

        client.playing_info = {}
        await coord.async_request_refresh()
        self.assertEqual(coord.current_source, "SmartTube")

        # Switch back to external HDMI input -> set_play_content + clears app tracking
        await coord.async_select_source("HDMI 2")
        self.assertIn(("set_play_content", "extInput:hdmi?port=2"), client.calls)
        self.assertEqual(coord.current_source, "HDMI 2")

    async def test_select_source_wakes_tv_when_off(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        client.power_status = "standby"
        entry = self._make_entry(
            options={
                OPT_INCLUDE_EXTERNAL_SOURCES: ["Apple TV"],
                OPT_INCLUDE_APPS: ["电视家"],
            }
        )
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        await coord.async_refresh_sources()
        await coord.async_config_entry_first_refresh()
        self.assertFalse(coord.is_on)

        await coord.async_select_source("电视家")
        self.assertTrue(coord.is_on)
        self.assertIn(("turn_on", None), client.calls)
        self.assertIn(("set_active_app", "com.sony.dtv.dianshijia"), client.calls)
        self.assertEqual(coord.current_source, "电视家")

    async def test_volume_target_speaker_and_audiosystem(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry(options={OPT_SOUND_OUTPUT: "audioSystem"})
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]

        await coord.async_config_entry_first_refresh()
        self.assertIn(("get_volume_info", "audioSystem"), client.calls)
        self.assertAlmostEqual(coord.volume_level or 0.0, 0.4)
        self.assertTrue(coord.is_volume_muted)

        await coord.async_set_volume_level(0.33)
        self.assertIn(("volume_level", (33, "audioSystem")), client.calls)

        await coord.async_volume_up()
        self.assertIn(("volume_up", (1, {"target": "audioSystem"})), client.calls)

        await coord.async_volume_mute(False)
        self.assertIn(("volume_mute", False), client.calls)

    async def test_unreachable_tv_stays_off_without_crashing(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        client.unreachable = True
        entry = self._make_entry()
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]

        await coord.async_config_entry_first_refresh()
        self.assertFalse(coord.is_on)
        self.assertIsNone(coord.current_source)

        # Turn on still works via WoL even if previously unreachable
        await coord.async_turn_on()
        self.assertTrue(coord.is_on)
        self.assertIn(("turn_on", None), client.calls)

    async def test_media_player_homekit_remote_key_listener(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry(options={OPT_INFO_KEY_COMMAND: "Options"})
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        await coord.async_config_entry_first_refresh()

        mp = BraviaHomeKitMediaPlayer(coord)
        mp.hass = hass
        mp.entity_id = "media_player.sony_tv"
        await mp.async_added_to_hass()

        # Matching entity_id events are forwarded to Sony IRCC
        for hk_key in ("arrow_up", "select", "back", "information", "play_pause"):
            hass.bus.fire(
                EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED,
                {"entity_id": "media_player.sony_tv", "key_name": hk_key},
            )
        # Non-matching entity_id event is ignored
        hass.bus.fire(
            EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED,
            {"entity_id": "media_player.other_tv", "key_name": "arrow_down"},
        )
        await hass.async_block_till_done()

        sent_commands = [arg for name, arg in client.calls if name == "send_command"]
        self.assertEqual(sent_commands, ["Up", "Confirm", "Return", "Options", "Pause"])

        # After removal, events are no longer handled
        mp.remove()
        hass.bus.fire(
            EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED,
            {"entity_id": "media_player.sony_tv", "key_name": "arrow_left"},
        )
        await hass.async_block_till_done()
        sent_after = [arg for name, arg in client.calls if name == "send_command"]
        self.assertEqual(sent_after, ["Up", "Confirm", "Return", "Options", "Pause"])

    async def test_remote_entity_send_command_repeats(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry()
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        await coord.async_config_entry_first_refresh()

        remote = BraviaHomeKitRemote(coord)
        await remote.async_send_command(["VolumeUp", "Confirm"], num_repeats=2)

        sent = [arg for name, arg in client.calls if name == "send_command"]
        self.assertEqual(sent, ["VolumeUp", "Confirm", "VolumeUp", "Confirm"])

    async def test_options_flow_merges_saved_and_discovered_items(self) -> None:
        self.assertEqual(
            _merge_options(["HDMI 1", "HDMI 2"], ["HDMI 2", "Legacy CEC"]),
            ["HDMI 1", "HDMI 2", "Legacy CEC"],
        )

        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry(
            options={
                OPT_INCLUDE_EXTERNAL_SOURCES: ["Apple TV"],
                OPT_INCLUDE_APPS: ["SmartTube", "电视家"],
            }
        )
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        await coord.async_config_entry_first_refresh()
        entry.runtime_data = coord

        flow = BraviaHomeKitOptionsFlow()
        flow.config_entry = entry
        result = await flow.async_step_init()
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "init")

    async def test_cold_boot_off_preserves_sources_and_resolves_uri_on_wake(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        client.unreachable = True
        entry = self._make_entry(
            options={
                OPT_INCLUDE_EXTERNAL_SOURCES: ["Apple TV", "HDMI 2"],
                OPT_INCLUDE_APPS: ["SmartTube", "电视家"],
            }
        )
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        coord._wake_retry_delay = 0.0

        # Cold start while TV is off/unreachable still exposes configured source_list
        await coord.async_config_entry_first_refresh()
        self.assertFalse(coord.is_on)
        self.assertEqual(
            list(coord.available_sources.keys()),
            ["Apple TV", "HDMI 2", "SmartTube", "电视家"],
        )

        # Selecting an app wakes TV, resolves real URI, and launches app
        await coord.async_select_source("电视家")
        self.assertTrue(coord.is_on)
        self.assertIn(("turn_on", None), client.calls)
        self.assertIn(("set_active_app", "com.sony.dtv.dianshijia"), client.calls)
        self.assertEqual(coord.current_source, "电视家")

    async def test_config_flow_psk_and_pin_and_auth_error(self) -> None:
        hass = HomeAssistant()
        fake = FakeBraviaClient()
        pair_calls: list[tuple[str, str]] = []
        auth_fail = {"flag": False}

        class FlowClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

            async def pair(self, clientid: str, nickname: str) -> None:
                pair_calls.append((clientid, nickname))

            async def connect(self, **kwargs: Any) -> None:
                if auth_fail["flag"]:
                    raise BraviaAuthError("bad creds")
                await fake.connect(**kwargs)

            async def get_system_info(self) -> dict[str, str]:
                return await fake.get_system_info()

        orig_client = config_flow_mod.BraviaClient
        config_flow_mod.BraviaClient = FlowClient  # type: ignore[assignment]
        try:
            # 1. PSK success
            flow = BraviaHomeKitConfigFlow()
            flow.hass = hass
            step1 = await flow.async_step_user({CONF_HOST: "192.168.180.159", CONF_USE_PSK: True})
            self.assertEqual(step1["step_id"], "authorize_psk")

            auth_fail["flag"] = True
            err_res = await flow.async_step_authorize_psk({CONF_PSK: "wrong"})
            self.assertEqual(err_res["errors"], {"base": "invalid_auth"})

            auth_fail["flag"] = False
            done = await flow.async_step_authorize_psk({CONF_PSK: "sony"})
            self.assertEqual(done["type"], "create_entry")
            self.assertEqual(done["title"], "SONY TV")
            self.assertEqual(done["data"][CONF_MAC], "aa:bb:cc:dd:ee:ff")
            self.assertTrue(done["data"][CONF_USE_PSK])

            # 2. PIN flow
            pin_flow = BraviaHomeKitConfigFlow()
            pin_flow.hass = hass
            pin_step = await pin_flow.async_step_user({CONF_HOST: "192.168.180.159", CONF_USE_PSK: False})
            self.assertEqual(pin_step["step_id"], "authorize_pin")
            self.assertEqual(len(pair_calls), 1)
            pin_done = await pin_flow.async_step_authorize_pin({CONF_PIN: "1234"})
            self.assertEqual(pin_done["type"], "create_entry")
            self.assertFalse(pin_done["data"][CONF_USE_PSK])
        finally:
            config_flow_mod.BraviaClient = orig_client  # type: ignore[assignment]

    async def test_diagnostics_redacts_secrets(self) -> None:
        hass = HomeAssistant()
        client = FakeBraviaClient()
        entry = self._make_entry()
        entry.data[CONF_PIN] = "1234"
        coord = BraviaHomeKitCoordinator(hass, client, entry)  # type: ignore[arg-type]
        await coord.async_config_entry_first_refresh()
        entry.runtime_data = coord

        diag = await async_get_config_entry_diagnostics(hass, entry)
        self.assertEqual(diag["entry"]["data"][CONF_PSK], "**REDACTED**")
        self.assertEqual(diag["entry"]["data"][CONF_PIN], "**REDACTED**")
        self.assertIn("Apple TV", diag["coordinator"]["external_sources"])

    def test_json_metadata_and_translation_keys_match(self) -> None:
        hacs = json.loads((ROOT_DIR / "hacs.json").read_text(encoding="utf-8"))
        manifest = json.loads(
            (INTEGRATION_DIR / "manifest.json").read_text(encoding="utf-8")
        )
        strings = json.loads(
            (INTEGRATION_DIR / "strings.json").read_text(encoding="utf-8")
        )
        en = json.loads(
            (INTEGRATION_DIR / "translations" / "en.json").read_text(encoding="utf-8")
        )
        zh = json.loads(
            (INTEGRATION_DIR / "translations" / "zh-Hans.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(hacs["name"], "Bravia HomeKit")
        self.assertEqual(manifest["domain"], "bravia_homekit")
        self.assertEqual(manifest["requirements"], ["pybravia>=0.5.3"])

        icon_bytes = (INTEGRATION_DIR / "brand" / "icon.png").read_bytes()
        self.assertTrue(icon_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        icon2x_bytes = (INTEGRATION_DIR / "brand" / "icon@2x.png").read_bytes()
        self.assertTrue(icon2x_bytes.startswith(b"\x89PNG\r\n\x1a\n"))

        def _key_tree(obj: Any) -> Any:
            if isinstance(obj, dict):
                return {k: _key_tree(v) for k, v in sorted(obj.items())}
            return None

        self.assertEqual(_key_tree(strings), _key_tree(en))
        self.assertEqual(_key_tree(strings), _key_tree(zh))


if __name__ == "__main__":
    unittest.main()
