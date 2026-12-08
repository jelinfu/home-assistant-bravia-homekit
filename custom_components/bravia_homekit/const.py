"""Constants for the Bravia HomeKit integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "bravia_homekit"
PLATFORMS: list[Platform] = [Platform.MEDIA_PLAYER, Platform.REMOTE]

DEFAULT_NAME = "Sony Bravia TV"
DEFAULT_CLIENT_ID = "HomeAssistantBraviaHomeKit"
DEFAULT_NICKNAME = "Home Assistant Bravia HomeKit"
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 60

CONF_USE_PSK = "use_psk"
CONF_PSK = "psk"
CONF_CLIENT_ID = "client_id"
CONF_NICKNAME = "nickname"

OPT_SOUND_OUTPUT = "sound_output"
OPT_INCLUDE_EXTERNAL_SOURCES = "include_external_sources"
OPT_INCLUDE_APPS = "include_apps"
OPT_INFO_KEY_COMMAND = "info_key_command"
OPT_SCAN_INTERVAL = "scan_interval"

DEFAULT_SOUND_OUTPUT = "speaker"
SOUND_OUTPUT_OPTIONS: list[str] = ["speaker", "audioSystem", "headphone"]

DEFAULT_INFO_KEY_COMMAND = "Home"
INFO_KEY_COMMAND_OPTIONS: list[str] = ["Home", "Options", "Display"]

EVENT_HOMEKIT_TV_REMOTE_KEY_PRESSED = "homekit_tv_remote_key_pressed"

HOMEKIT_KEY_MAP: dict[str, str] = {
    "arrow_up": "Up",
    "arrow_down": "Down",
    "arrow_left": "Left",
    "arrow_right": "Right",
    "select": "Confirm",
    "back": "Return",
    "exit": "Exit",
    "rewind": "Rewind",
    "fast_forward": "Forward",
    "next_track": "Next",
    "previous_track": "Prev",
}
