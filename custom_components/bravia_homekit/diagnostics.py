"""Diagnostics support for Bravia HomeKit."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PIN
from homeassistant.core import HomeAssistant

from .const import CONF_PSK
from .coordinator import BraviaHomeKitCoordinator

TO_REDACT = {CONF_PSK, CONF_PIN}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry with secrets redacted."""
    coordinator: BraviaHomeKitCoordinator | None = getattr(entry, "runtime_data", None)

    diag: dict[str, Any] = {
        "entry": {
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        }
    }

    if coordinator is not None:
        diag["coordinator"] = {
            "is_on": coordinator.is_on,
            "volume_level": coordinator.volume_level,
            "is_volume_muted": coordinator.is_volume_muted,
            "sound_output": coordinator.sound_output,
            "info_key_command": coordinator.info_key_command,
            "current_source": coordinator.current_source,
            "external_sources": list(coordinator.external_sources.keys()),
            "app_sources": list(coordinator.app_sources.keys()),
            "available_sources": list(coordinator.available_sources.keys()),
        }

    return diag
