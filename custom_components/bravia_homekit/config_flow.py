"""Config flow and Options flow for Bravia HomeKit."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from pybravia import (
    BraviaAuthError,
    BraviaClient,
    BraviaConnectionError,
    BraviaError,
    BraviaNotSupported,
)
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PIN
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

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
    INFO_KEY_COMMAND_OPTIONS,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    OPT_INCLUDE_APPS,
    OPT_INCLUDE_EXTERNAL_SOURCES,
    OPT_INFO_KEY_COMMAND,
    OPT_SCAN_INTERVAL,
    OPT_SOUND_OUTPUT,
    SOUND_OUTPUT_OPTIONS,
)
from .coordinator import BraviaHomeKitCoordinator

_LOGGER = logging.getLogger(__name__)


def _merge_options(discovered: list[str], saved: list[str] | None) -> list[str]:
    """Combine discovered names with previously saved selections without duplicates."""
    merged: list[str] = list(discovered)
    if saved:
        for item in saved:
            if item not in merged:
                merged.append(item)
    return merged


class BraviaHomeKitConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Bravia HomeKit."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize transient flow state."""
        super().__init__()
        self._host: str = ""
        self._use_psk: bool = True
        self._client_id: str = DEFAULT_CLIENT_ID
        self._nickname: str = DEFAULT_NICKNAME

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return BraviaHomeKitOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step (host & authentication mode)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._host = str(user_input[CONF_HOST]).strip()
            self._use_psk = bool(user_input.get(CONF_USE_PSK, True))
            if self._use_psk:
                return await self.async_step_authorize_psk()
            return await self.async_step_authorize_pin()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_USE_PSK, default=True): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_authorize_psk(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle Pre-Shared Key (PSK) authentication."""
        errors: dict[str, str] = {}

        if user_input is not None:
            psk = str(user_input[CONF_PSK]).strip()
            info, err_key = await self._async_try_connect(psk=psk)
            if err_key:
                errors["base"] = err_key
            else:
                return await self._async_finish_entry(
                    info,
                    {
                        CONF_HOST: self._host,
                        CONF_USE_PSK: True,
                        CONF_PSK: psk,
                    },
                )

        return self.async_show_form(
            step_id="authorize_psk",
            data_schema=vol.Schema({vol.Required(CONF_PSK): str}),
            errors=errors,
        )

    async def async_step_authorize_pin(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle on-screen PIN authentication."""
        errors: dict[str, str] = {}

        if user_input is None:
            session = async_get_clientsession(self.hass)
            client = BraviaClient(host=self._host, session=session)
            try:
                await client.pair(self._client_id, self._nickname)
            except BraviaConnectionError:
                errors["base"] = "cannot_connect"
            except BraviaNotSupported:
                errors["base"] = "unsupported_model"
            except BraviaError:
                errors["base"] = "unknown"
        else:
            pin = str(user_input[CONF_PIN]).strip()
            info, err_key = await self._async_try_connect(pin=pin)
            if err_key:
                errors["base"] = err_key
            else:
                return await self._async_finish_entry(
                    info,
                    {
                        CONF_HOST: self._host,
                        CONF_USE_PSK: False,
                        CONF_PIN: pin,
                        CONF_CLIENT_ID: self._client_id,
                        CONF_NICKNAME: self._nickname,
                    },
                )

        return self.async_show_form(
            step_id="authorize_pin",
            data_schema=vol.Schema({vol.Required(CONF_PIN): str}),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when existing PSK/PIN stops working."""
        self._host = str(entry_data[CONF_HOST])
        self._use_psk = bool(entry_data.get(CONF_USE_PSK, True))
        self._client_id = str(entry_data.get(CONF_CLIENT_ID, DEFAULT_CLIENT_ID))
        self._nickname = str(entry_data.get(CONF_NICKNAME, DEFAULT_NICKNAME))
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt user for updated PSK or PIN during reauth."""
        if self._use_psk:
            return await self.async_step_authorize_psk(user_input)
        return await self.async_step_authorize_pin(user_input)

    async def _async_try_connect(
        self,
        *,
        psk: str | None = None,
        pin: str | None = None,
    ) -> tuple[dict[str, str], str | None]:
        """Attempt connection and fetch system info, returning (info, error_key)."""
        session = async_get_clientsession(self.hass)
        client = BraviaClient(host=self._host, session=session)
        try:
            if psk is not None:
                await client.connect(psk=psk)
            else:
                await client.connect(
                    pin=pin,
                    clientid=self._client_id,
                    nickname=self._nickname,
                )
            info = await client.get_system_info()
            return info or {}, None
        except BraviaAuthError:
            return {}, "invalid_auth"
        except BraviaConnectionError:
            return {}, "cannot_connect"
        except BraviaNotSupported:
            return {}, "unsupported_model"
        except BraviaError as err:
            _LOGGER.exception("Unexpected Bravia connection error: %s", err)
            return {}, "unknown"

    async def _async_finish_entry(
        self,
        info: dict[str, str],
        data: dict[str, Any],
    ) -> ConfigFlowResult:
        """Finalize unique_id and create or update the config entry."""
        raw_mac = info.get("macAddr")
        mac = format_mac(raw_mac) if raw_mac else None
        unique_id = mac or self._host

        if mac:
            data[CONF_MAC] = mac

        await self.async_set_unique_id(unique_id)
        if self.context.get("source") == "reauth":
            reauth_entry = self._get_reauth_entry()
            return self.async_update_reload_and_abort(
                reauth_entry,
                data_updates=data,
            )

        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        title = info.get("name") or info.get("model") or DEFAULT_NAME
        return self.async_create_entry(title=title, data=data)


class BraviaHomeKitOptionsFlow(OptionsFlow):
    """Handle options for Bravia HomeKit (sources, apps, sound output, remote key)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage Bravia HomeKit options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        coordinator: BraviaHomeKitCoordinator | None = getattr(
            self.config_entry, "runtime_data", None
        )
        if (
            coordinator is not None
            and coordinator.is_on
            and (not coordinator.external_sources or not coordinator.app_sources)
        ):
            try:
                await coordinator.async_refresh_sources()
            except BraviaError as err:
                _LOGGER.debug("Could not refresh sources in options flow: %s", err)

        discovered_ext = (
            list(coordinator.external_sources.keys()) if coordinator else []
        )
        discovered_apps = (
            list(coordinator.app_sources.keys()) if coordinator else []
        )

        saved_ext = self.config_entry.options.get(OPT_INCLUDE_EXTERNAL_SOURCES)
        saved_apps = self.config_entry.options.get(OPT_INCLUDE_APPS, [])

        ext_choices = _merge_options(discovered_ext, saved_ext)
        app_choices = _merge_options(discovered_apps, saved_apps)

        default_ext = (
            list(saved_ext) if saved_ext is not None else list(discovered_ext)
        )
        default_apps = list(saved_apps)

        schema = vol.Schema(
            {
                vol.Optional(
                    OPT_INCLUDE_EXTERNAL_SOURCES,
                    default=default_ext,
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=item, label=item)
                            for item in ext_choices
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
                vol.Optional(
                    OPT_INCLUDE_APPS,
                    default=default_apps,
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=item, label=item)
                            for item in app_choices
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
                vol.Required(
                    OPT_SOUND_OUTPUT,
                    default=self.config_entry.options.get(
                        OPT_SOUND_OUTPUT, DEFAULT_SOUND_OUTPUT
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=opt, label=opt)
                            for opt in SOUND_OUTPUT_OPTIONS
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    OPT_INFO_KEY_COMMAND,
                    default=self.config_entry.options.get(
                        OPT_INFO_KEY_COMMAND, DEFAULT_INFO_KEY_COMMAND
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=opt, label=opt)
                            for opt in INFO_KEY_COMMAND_OPTIONS
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    OPT_SCAN_INTERVAL,
                    default=int(
                        self.config_entry.options.get(
                            OPT_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        )
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL,
                        max=MAX_SCAN_INTERVAL,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
