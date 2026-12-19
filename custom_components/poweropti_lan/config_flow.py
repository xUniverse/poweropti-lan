"""Set up or move a PowerOpti by entering one local address."""

from typing import Any

try:
    import probatio as schema
except ImportError:  # Older Home Assistant releases use Voluptuous schemas.
    import voluptuous as schema

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import (
    InvalidTime,
    PowerOptiClient,
    Unreachable,
    UnsupportedReply,
    normalize_host,
)
from .const import DOMAIN, NAME


class PowerOptiFlow(ConfigFlow, domain=DOMAIN):
    """The snapshot does not contain a serial number. Never use an IP as a unique ID."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._address_step("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._address_step("reconfigure", user_input)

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
                client = PowerOptiClient(async_get_clientsession(self.hass), host)
                try:
                    await client.async_read()
                except InvalidTime:
                    errors["base"] = "invalid_time"
                except Unreachable:
                    errors["base"] = "cannot_connect"
                except UnsupportedReply:
                    errors["base"] = "unsupported"
                else:
                    # Check again after awaiting the device to avoid duplicate setups.
                    self._async_abort_entries_match(data)
                    title = f"{NAME} ({host})"
                    if entry is not None:
                        return self.async_update_reload_and_abort(
                            entry, title=title, data_updates=data
                        )
                    return self.async_create_entry(title=title, data=data)

        form = schema.Schema({schema.Required(CONF_HOST): str})
        suggestions = (
            user_input if user_input is not None else (entry.data if entry else {})
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(form, suggestions),
            errors=errors,
        )
