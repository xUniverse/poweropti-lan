"""Real HA Core and local HTTP fixture. No access to the user's network."""

import asyncio
import base64
import json
import tempfile
import time
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation
from homeassistant.setup import async_setup_component

DOMAIN = "poweropti_lan"
HOST = "192.168.1.50"


class LocalMeter:
    """Accept real HTTP requests but route them only to the loopback test server."""

    def __init__(self):
        self.watts = -241
        self.imported = 1234567
        self.exported = 11234
        self.age = 0
        self.mode = "valid"
        self.calls = []
        self.requests = []
        app = web.Application()
        app.router.add_post("/rpc", self.reply)
        self.server = TestServer(app, host="127.0.0.1")

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.mode == "timeout":
            raise TimeoutError
        return self.http.post(self.server.make_url("/rpc"), **kwargs)

    async def reply(self, request):
        self.requests.append(await request.json())
        if self.mode == "redirect":
            raise web.HTTPFound(location="/unexpected")
        if self.mode == "invalid":
            return web.Response(body=b"{}")
        if self.mode == "oversize":
            return web.Response(body=b" " * 2049)
        line = f"0 {int(time.time()) - self.age} {self.watts} {self.imported} 0 0 {self.exported} 87"
        payload = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": base64.b64encode(line.encode()).decode(),
            }
        ).encode()
        response = web.StreamResponse()
        await response.prepare(request)
        await response.write(payload[:21])
        await response.write(payload[21:])
        await response.write_eof()
        return response


class HomeAssistantTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loop = asyncio.get_running_loop()
        self.loop.set_debug(False)
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.hass = hass = core.HomeAssistant(tmp)
        hass.config.skip_pip = True
        hass.config.language = "de"
        loader.async_setup(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        self.assertIn(DOMAIN, await loader.async_get_custom_components(hass))
        self.assertIsNot(await bootstrap.async_load_base_functionality(hass), False)
        self.assertTrue(await async_setup_component(hass, "sensor", {}))
        self.meter = meter = LocalMeter()
        await self.enterAsyncContext(meter.server)
        meter.http = await self.enterAsyncContext(ClientSession())
        for module in ("config_flow", "coordinator"):
            self.enterContext(
                patch(
                    f"custom_components.{DOMAIN}.{module}.async_get_clientsession",
                    return_value=meter,
                )
            )
        self.flow = hass.config_entries.flow

    async def asyncTearDown(self):
        for entry in list(self.hass.config_entries.async_entries(DOMAIN)):
            await self.hass.config_entries.async_remove(entry.entry_id)
        await self.hass.async_stop(force=True)

    async def start(self):
        form = await self.flow.async_init(DOMAIN, context={"source": "user"})
        self.assertEqual(form["type"], "form")
        self.assertEqual([str(k) for k in form["data_schema"].schema], ["host"])
        return form["flow_id"]

    async def add(self, host=HOST):
        result = await self.flow.async_configure(await self.start(), {"host": host})
        self.assertEqual(result["type"], "create_entry")
        await self.hass.async_block_till_done()
        entry = result["result"]
        self.assertEqual(entry.state, config_entries.ConfigEntryState.LOADED)
        return entry

    def identities(self, entry):
        entries = er.async_entries_for_config_entry(
            er.async_get(self.hass), entry.entry_id
        )
        self.assertEqual(len(entries), 3)
        return {e.unique_id: e.entity_id for e in entries}

    def values(self):
        return {v.entity_id: v for v in self.hass.states.async_all("sensor")}

    async def test_setup_readings_and_duplicate(self):
        entry = await self.add()
        self.assertEqual(entry.data, {"host": HOST})
        devices = dr.async_entries_for_config_entry(
            dr.async_get(self.hass), entry.entry_id
        )
        self.assertEqual(len(devices), 1)
        self.assertEqual(len(self.identities(entry)), 3)
        s = self.values()
        self.assertEqual(len(s), 3)
        p = s["sensor.poweropti_lan_netzleistung"]
        self.assertEqual(p.state, "-241")
        self.assertEqual(p.attributes["unit_of_measurement"], "W")
        self.assertEqual(p.attributes["state_class"], "measurement")
        for key, attr, expected in [
            ("netzbezug", "bezug_kwh", 1234.567),
            ("einspeisung", "einspeisung_kwh", 11.234),
        ]:
            v = s[f"sensor.poweropti_lan_{key}"]
            self.assertEqual(float(v.state), expected)
            self.assertEqual(p.attributes[attr], expected)
            self.assertEqual(v.attributes["unit_of_measurement"], "kWh")
            self.assertEqual(v.attributes["state_class"], "total_increasing")
            self.assertEqual(v.attributes["device_class"], "energy")
        self.assertEqual(self.meter.calls[0][0], f"http://{HOST}/rpc")
        self.assertFalse(self.meter.calls[0][1]["allow_redirects"])
        self.assertEqual(
            self.meter.requests[0],
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "getConfig",
                "params": {"key": "tnerruc"},
            },
        )
        self.assertEqual(entry.runtime_data.update_interval.total_seconds(), 5)
        count = len(self.meter.calls)
        result = await self.flow.async_configure(
            await self.start(), {"host": "  " + HOST + " "}
        )
        self.assertEqual(result["reason"], "already_configured")
        self.assertEqual(len(self.meter.calls), count)
        await entry.runtime_data.async_refresh()
        self.assertEqual(len(self.meter.calls), count + 1)
        for lang, label in [("en", "IP address"), ("de", "IP-Adresse")]:
            translations = await translation.async_get_translations(
                self.hass, lang, "config", [DOMAIN]
            )
            self.assertEqual(
                translations[f"component.{DOMAIN}.config.step.user.data.host"], label
            )

    async def test_errors_can_be_corrected_in_same_form(self):
        flow_id = await self.start()
        result = await self.flow.async_configure(flow_id, {"host": "example.net"})
        self.assertEqual(result["errors"], {"host": "invalid_host"})
        self.assertFalse(self.meter.calls)
        for mode, age, expected in [
            ("invalid", 0, "unsupported"),
            ("redirect", 0, "unsupported"),
            ("oversize", 0, "unsupported"),
            ("valid", 40, "invalid_time"),
            ("timeout", 0, "cannot_connect"),
        ]:
            self.meter.mode, self.meter.age = mode, age
            result = await self.flow.async_configure(flow_id, {"host": HOST})
            self.assertEqual(result["errors"], {"base": expected})
        self.assertFalse(self.hass.config_entries.async_entries(DOMAIN))
        self.meter.mode = "valid"
        result = await self.flow.async_configure(flow_id, {"host": HOST})
        self.assertEqual(result["type"], "create_entry")

    async def test_recovery_and_falling_counter(self):
        entry = await self.add()
        coordinator = entry.runtime_data
        for problem in ("timeout", "backwards", "stale"):
            self.meter.mode = problem
            self.meter.age = 60 if problem == "stale" else 0
            self.meter.imported = 0 if problem == "backwards" else 1234567
            with self.assertLogs(level="ERROR"):
                await coordinator.async_refresh()
            self.assertFalse(coordinator.last_update_success)
            self.assertEqual({s.state for s in self.values().values()}, {"unavailable"})
            self.meter.age = 0
            self.meter.imported = 1234567
            self.meter.mode = "valid"
            await coordinator.async_refresh()
            self.assertTrue(coordinator.last_update_success)
            self.assertEqual(
                self.values()["sensor.poweropti_lan_netzleistung"].state, "-241"
            )
        self.meter.watts = 0
        self.meter.imported += 1
        await coordinator.async_refresh()
        self.assertEqual(self.values()["sensor.poweropti_lan_netzleistung"].state, "0")
        self.assertEqual(
            self.values()["sensor.poweropti_lan_netzbezug"].state, "1234.568"
        )

    async def test_reconfigure_and_unload(self):
        entry = await self.add()
        old = self.identities(entry)
        form = await self.flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
        )
        result = await self.flow.async_configure(
            form["flow_id"], {"host": "192.168.1.52"}
        )
        self.assertEqual(result["reason"], "reconfigure_successful")
        await self.hass.async_block_till_done()
        self.assertEqual(entry.data["host"], "192.168.1.52")
        self.assertEqual(self.identities(entry), old)
        self.assertEqual(self.meter.calls[-1][0], "http://192.168.1.52/rpc")
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
        self.assertEqual(entry.state, config_entries.ConfigEntryState.NOT_LOADED)

    async def test_two_devices(self):
        first = await self.add()
        second = await self.add("192.168.1.51")
        self.assertEqual(len(self.values()), 6)
        self.assertFalse(set(self.identities(first)) & set(self.identities(second)))
        form = await self.flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": first.entry_id}
        )
        result = await self.flow.async_configure(
            form["flow_id"], {"host": "192.168.1.51"}
        )
        self.assertEqual(result["reason"], "already_configured")
        self.assertEqual(first.data["host"], HOST)

    async def test_poll_once_for_three_sensors(self):
        entry = await self.add()
        initial = len(self.meter.calls)
        self.meter.watts = 753
        self.meter.imported += 5
        started = time.monotonic()
        async with asyncio.timeout(9):
            while self.values()["sensor.poweropti_lan_netzleistung"].state != "753":
                await asyncio.sleep(0.1)
        self.assertEqual(len(self.meter.calls), initial + 1)
        self.assertGreaterEqual(time.monotonic() - started, 3.8)
        self.assertEqual(
            self.values()["sensor.poweropti_lan_netzbezug"].state, "1234.572"
        )
        self.assertEqual(
            self.values()["sensor.poweropti_lan_einspeisung"].state, "11.234"
        )
        await self.hass.config_entries.async_unload(entry.entry_id)
        calls = len(self.meter.calls)
        await asyncio.sleep(5.8)
        self.assertEqual(len(self.meter.calls), calls)
