"""IP setup, confirmed mDNS discovery and configurable local polling."""

from typing import Any

try:
    import probatio as schema
except ImportError:
    import voluptuous as schema

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .client import (
    InvalidTime,
    MeterError,
    PowerOptiClient,
    Unreachable,
    normalize_host,
)
from .identity import migrate_defaults
from .const import DEFAULT_SECONDS, DOMAIN, INTERVAL, MAX_SECONDS, NAME


def _title_for(entry: ConfigEntry, host: str) -> str:
    """Follow the address in generated titles, but keep names chosen by the user."""
    if entry.title == f"{NAME} ({entry.data[CONF_HOST]})":
        return f"{NAME} ({host})"
    return entry.title


class PowerOptiFlow(ConfigFlow, domain=DOMAIN):
    """Use a hardware ID for discovery and keep manual setup for legacy devices."""

    VERSION = 1
    _discovered: str

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        return PollOptions()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._address_step("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._address_step("reconfigure", user_input)

    async def _probe(self, host: str) -> str | None:
        client = PowerOptiClient(async_get_clientsession(self.hass), host)
        await client.async_read()
        return await client.async_box_id()

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        if discovery_info.port != 80 or not discovery_info.name.lower().startswith(
            "powerfox"
        ):
            return self.async_abort(reason="unsupported")
        for address in (discovery_info.ip_address, *discovery_info.ip_addresses):
            try:
                self._discovered = normalize_host(str(address))
                break
            except ValueError:
                continue
        else:
            return self.async_abort(reason="unsupported")
        self._async_abort_entries_match({CONF_HOST: self._discovered})
        try:
            identifier = await self._probe(self._discovered)
        except MeterError:
            return self.async_abort(reason="cannot_connect")
        if not identifier:
            return self.async_abort(reason="unsupported")
        entry = await self.async_set_unique_id(identifier)
        if entry and entry.data.get(CONF_HOST):
            self.hass.config_entries.async_update_entry(
                entry, title=_title_for(entry, self._discovered)
            )
        # The box ID was just verified at the new address.
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._discovered})
        self.context["title_placeholders"] = {"host": self._discovered}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        host = self._discovered
        if user_input is None:
            return self.async_show_form(
                step_id="zeroconf_confirm",
                data_schema=schema.Schema({}),
                description_placeholders={"host": host},
            )
        try:
            if await self._probe(host) != self.unique_id:
                return self.async_abort(reason="wrong_device")
        except MeterError:
            return self.async_abort(reason="cannot_connect")
        self._abort_if_unique_id_configured()
        self._async_abort_entries_match({CONF_HOST: host})
        return self.async_create_entry(title=f"{NAME} ({host})", data={CONF_HOST: host})

    async def _address_step(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                host = normalize_host(user_input[CONF_HOST])
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                data = {CONF_HOST: host}
                self._async_abort_entries_match(data)
                try:
                    box = await self._probe(host)
                except InvalidTime:
                    errors["base"] = "invalid_time"
                except Unreachable:
                    errors["base"] = "cannot_connect"
                except MeterError:
                    errors["base"] = "unsupported"
                else:
                    self._async_abort_entries_match(data)
                    if entry and entry.unique_id and box != entry.unique_id:
                        errors["base"] = "wrong_device"
                    else:
                        # An open discovery card must not block the manual dialog.
                        existing = await self.async_set_unique_id(
                            box, raise_on_progress=False
                        )
                        if existing and existing is not entry:
                            return self.async_abort(reason="already_configured")
                        if entry:
                            return self.async_update_reload_and_abort(
                                entry,
                                title=_title_for(entry, host),
                                data_updates=data,
                                unique_id=box,
                            )
                        return self.async_create_entry(
                            title=f"{NAME} ({host})", data=data
                        )
        form = schema.Schema({schema.Required(CONF_HOST): str})
        suggestions = (
            user_input if user_input is not None else (entry.data if entry else {})
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(form, suggestions),
            errors=errors,
        )


class PollOptions(OptionsFlowWithReload):
    """Set an independent whole-second interval for each device."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            seconds = user_input[INTERVAL]
            if 1 <= seconds <= MAX_SECONDS and int(seconds) == seconds:
                if user_input.get("migrate_ids", False):
                    error = migrate_defaults(self.hass, self.config_entry)
                    if error:
                        return self.async_abort(reason=error)
                return self.async_create_entry(data={INTERVAL: int(seconds)})
            errors[INTERVAL] = "invalid_interval"
        current = self.config_entry.options.get(INTERVAL, DEFAULT_SECONDS)
        return self.async_show_form(
            step_id="init",
            data_schema=schema.Schema(
                {
                    schema.Optional("migrate_ids", default=False): bool,
                    schema.Required(INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=1,
                            max=MAX_SECONDS,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    )
                }
            ),
            errors=errors,
        )
