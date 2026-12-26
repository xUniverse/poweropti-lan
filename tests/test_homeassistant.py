"""Real HA Core and local HTTP fixture. No access to the user's network."""

import asyncio
import base64
import json
import tempfile
import time
from ipaddress import ip_address
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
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
        self.failures = 0
        self.box = ""
        self.obis = False
        self.signal = "-51"
        self.calls = []
        self.requests = []
        app = web.Application()
        app.router.add_post("/rpc", self.reply)
        self.server = TestServer(app, host="127.0.0.1")

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.failures:
            self.failures -= 1
            raise TimeoutError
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
        meter_status = 1 if self.mode == "fault" else 0
        line = f"{meter_status} {int(time.time()) - self.age} {self.watts} {self.imported} 0 0 {self.exported} 87"
        key = self.requests[-1]["params"]["key"]
        if key == "box_id":
            line = self.box
        elif key == "wifi_rssi":
            line = self.signal
        elif key == "atad_tsetal":
            line = ""
            if self.obis:
                line = json.dumps(
                    [
                        {
                            "t": int(time.time()) - self.age,
                            "div": 0,
                            "d": [
                                {"o": "0100100700ff", "v": str(self.watts)},
                                {"o": "0100010800ff", "v": str(self.imported)},
                                {"o": "0100020800ff", "v": str(self.exported)},
                                {"o": "0100010801ff", "v": "10100"},
                                {"o": "0100010802ff", "v": "20200"},
                            ],
                        }
                    ]
                )
        if self.mode == "garbled" and key in ("atad_tsetal", "tnerruc"):
            line = ""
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
        self.assertEqual(len(entries), 8)
        return {e.unique_id: e.entity_id for e in entries}

    def values(self):
        return {v.entity_id: v for v in self.hass.states.async_all("sensor")}

    async def test_setup_readings_and_duplicate(self):
        entry = await self.add()
        self.assertEqual(entry.data, {"host": HOST})
        self.assertEqual(entry.title, f"LAN Meter für Poweropti ({HOST})")
        devices = dr.async_entries_for_config_entry(
            dr.async_get(self.hass), entry.entry_id
        )
        self.assertEqual(len(devices), 1)
        self.assertEqual(len(self.identities(entry)), 8)
        s = self.values()
        self.assertEqual(len(s), 5)
        p = s["sensor.powerfox_lan_netzleistung"]
        self.assertEqual(p.state, "-241")
        self.assertEqual(p.attributes["unit_of_measurement"], "W")
        self.assertEqual(p.attributes["state_class"], "measurement")
        for key, attr, expected in [
            ("netzbezug", "bezug_kwh", 1234.567),
            ("einspeisung", "einspeisung_kwh", 11.234),
        ]:
            v = s[f"sensor.powerfox_lan_{key}"]
            self.assertEqual(float(v.state), expected)
            self.assertEqual(p.attributes[attr], expected)
            self.assertEqual(v.attributes["unit_of_measurement"], "kWh")
            self.assertEqual(v.attributes["state_class"], "total_increasing")
            self.assertEqual(v.attributes["device_class"], "energy")
        self.assertEqual(self.meter.calls[0][0], f"http://{HOST}/rpc")
        self.assertFalse(self.meter.calls[0][1]["allow_redirects"])
        self.assertEqual(
            self.meter.requests[1],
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
            if problem == "timeout":
                await coordinator.async_refresh()
                await coordinator.async_refresh()
            with self.assertLogs(level="ERROR"):
                await coordinator.async_refresh()
            self.assertFalse(coordinator.last_update_success)
            states = self.values()
            quality = states.pop(self.identities(entry)[f"{entry.entry_id}_quality"])
            self.assertEqual(
                quality.state,
                {"backwards": "decreased", "timeout": "offline", "stale": "stale"}[
                    problem
                ],
            )
            self.assertEqual({s.state for s in states.values()}, {"unavailable"})
            self.meter.age = 0
            self.meter.imported = 1234567
            self.meter.mode = "valid"
            await coordinator.async_refresh()
            self.assertTrue(coordinator.last_update_success)
            self.assertEqual(
                self.values()["sensor.powerfox_lan_netzleistung"].state, "-241"
            )
        self.meter.watts = 0
        self.meter.imported += 1
        await coordinator.async_refresh()
        self.assertEqual(self.values()["sensor.powerfox_lan_netzleistung"].state, "0")
        self.assertEqual(
            self.values()["sensor.powerfox_lan_netzbezug"].state, "1234.568"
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
        self.assertEqual(len(self.values()), 10)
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
            while self.values()["sensor.powerfox_lan_netzleistung"].state != "753":
                await asyncio.sleep(0.1)
        self.assertEqual(len(self.meter.calls), initial + 1)
        self.assertGreaterEqual(time.monotonic() - started, 3.8)
        self.assertEqual(
            self.values()["sensor.powerfox_lan_netzbezug"].state, "1234.572"
        )
        self.assertEqual(
            self.values()["sensor.powerfox_lan_einspeisung"].state, "11.234"
        )
        await self.hass.config_entries.async_unload(entry.entry_id)
        calls = len(self.meter.calls)
        await asyncio.sleep(5.8)
        self.assertEqual(len(self.meter.calls), calls)

    def discovery(self, host=HOST):
        address = ip_address(host)
        info = ZeroconfServiceInfo(
            ip_address=address,
            ip_addresses=[address],
            port=80,
            hostname="powerfox.local.",
            type="_http._tcp.local.",
            name="powerfox._http._tcp.local.",
            properties={},
        )
        return self.flow.async_init(DOMAIN, context={"source": "zeroconf"}, data=info)

    async def test_auto_discovery_with_confirmation(self):
        self.meter.box = "02:00:00:00:00:01"
        self.meter.obis = True
        form = await self.discovery()
        self.assertEqual(form["step_id"], "zeroconf_confirm")
        self.assertFalse(self.hass.config_entries.async_entries(DOMAIN))
        result = await self.flow.async_configure(form["flow_id"], {})
        await self.hass.async_block_till_done()
        entry = result["result"]
        self.assertEqual(entry.unique_id, "020000000001")
        self.assertEqual(entry.runtime_data.status, "obis")
        old = self.identities(entry)
        self.assertEqual(
            (await self.discovery("192.168.1.51"))["reason"], "already_configured"
        )
        await self.hass.async_block_till_done()
        self.assertEqual(entry.data["host"], "192.168.1.51")
        self.assertEqual(entry.title, "LAN Meter für Poweropti (192.168.1.51)")
        self.assertEqual(self.identities(entry), old)
        self.assertEqual(self.meter.calls[-1][0], "http://192.168.1.51/rpc")

    async def test_discovery_keeps_custom_title(self):
        self.meter.box = "020000000001"
        entry = await self.add()
        self.hass.config_entries.async_update_entry(entry, title="Zähler Garage")
        await self.discovery("192.168.1.51")
        await self.hass.async_block_till_done()
        self.assertEqual(entry.data["host"], "192.168.1.51")
        self.assertEqual(entry.title, "Zähler Garage")

    async def test_discovery_of_other_reader_keeps_address(self):
        self.meter.box = "020000000001"
        entry = await self.add()
        self.meter.box = "020000000002"
        form = await self.discovery("192.168.1.51")
        self.assertEqual(form["step_id"], "zeroconf_confirm")
        self.assertEqual(entry.data["host"], HOST)

    async def test_manual_setup_while_discovery_is_pending(self):
        self.meter.box = "020000000001"
        self.assertEqual((await self.discovery())["type"], "form")
        entry = await self.add()
        self.assertEqual(entry.unique_id, "020000000001")
        self.assertFalse(self.flow.async_progress())

    async def test_reconfigure_keeps_custom_title(self):
        entry = await self.add()
        for title, host, expected in (
            (entry.title, "192.168.1.52", "LAN Meter für Poweropti (192.168.1.52)"),
            ("Zähler Garage", "192.168.1.53", "Zähler Garage"),
        ):
            self.hass.config_entries.async_update_entry(entry, title=title)
            form = await self.flow.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            await self.flow.async_configure(form["flow_id"], {"host": host})
            await self.hass.async_block_till_done()
            self.assertEqual(entry.data["host"], host)
            self.assertEqual(entry.title, expected)

    async def test_single_timeout_is_retried(self):
        entry = await self.add()
        self.meter.watts = 753
        self.meter.failures = 1
        await entry.runtime_data.async_refresh()
        self.assertEqual(entry.runtime_data.status, "compact")
        self.assertEqual(self.values()["sensor.powerfox_lan_netzleistung"].state, "753")

    async def test_short_outage_keeps_values_for_two_polls(self):
        self.meter.box = "020000000001"
        entry = await self.add()
        c = entry.runtime_data
        power = "sensor.powerfox_lan_netzleistung"
        quality = self.identities(entry)[f"{entry.entry_id}_quality"]
        self.meter.mode = "timeout"
        for _ in range(2):
            await c.async_refresh()
            self.assertEqual(self.values()[power].state, "-241")
            self.assertEqual(self.values()[quality].state, "offline")
        with self.assertLogs(level="ERROR"):
            await c.async_refresh()
        self.assertEqual(self.values()[power].state, "unavailable")
        # A valid reading grants a fresh allowance, and the reader is verified again.
        self.meter.mode = "valid"
        await c.async_refresh()
        self.meter.mode = "timeout"
        await c.async_refresh()
        self.assertEqual(self.values()[power].state, "-241")
        self.meter.mode = "valid"
        self.meter.box = "020000000002"
        with self.assertLogs(level="ERROR"):
            await c.async_refresh()
        self.assertEqual(c.status, "identity")
        self.assertEqual(self.values()[power].state, "unavailable")

    async def test_garbled_reply_after_outage_keeps_values(self):
        """A reader coming back may first send something unreadable."""
        entry = await self.add()
        c = entry.runtime_data
        power = "sensor.powerfox_lan_netzleistung"
        quality = self.identities(entry)[f"{entry.entry_id}_quality"]
        for mode, status in (("timeout", "offline"), ("garbled", "invalid")):
            self.meter.mode = mode
            await c.async_refresh()
            self.assertEqual(self.values()[power].state, "-241")
            self.assertEqual(self.values()[quality].state, status)
        # Both kinds of failure share one allowance.
        with self.assertLogs(level="ERROR"):
            await c.async_refresh()
        self.assertEqual(self.values()[power].state, "unavailable")
        self.meter.mode = "valid"
        await c.async_refresh()
        self.assertEqual(self.values()[power].state, "-241")
        self.assertEqual(self.values()[quality].state, "compact")

    async def test_reported_meter_fault_is_never_bridged(self):
        entry = await self.add()
        self.meter.mode = "fault"
        with self.assertLogs(level="ERROR"):
            await entry.runtime_data.async_refresh()
        self.assertEqual(entry.runtime_data.status, "invalid")
        self.assertEqual(
            self.values()["sensor.powerfox_lan_netzleistung"].state, "unavailable"
        )

    async def test_implausible_jump_does_not_block_later_readings(self):
        entry = await self.add()
        c = entry.runtime_data
        for name in ("imported", "exported"):
            good = getattr(self.meter, name)
            setattr(self.meter, name, 10**12)
            with self.assertLogs(level="ERROR"):
                await c.async_refresh()
            self.assertEqual(c.status, "invalid")
            setattr(self.meter, name, good + 1)
            await c.async_refresh()
            self.assertTrue(c.last_update_success)
            self.assertEqual(c.status, "compact")

    async def test_outage_never_revives_values_after_invalid_data(self):
        entry = await self.add()
        self.meter.age = 60
        with self.assertLogs(level="ERROR"):
            await entry.runtime_data.async_refresh()
        self.meter.age = 0
        self.meter.mode = "timeout"
        await entry.runtime_data.async_refresh()
        self.assertEqual(
            self.values()["sensor.powerfox_lan_netzleistung"].state, "unavailable"
        )

    async def test_tariff_jump_only_hides_that_tariff(self):
        self.meter.obis = True
        entry = await self.add()
        c = entry.runtime_data
        c._counters["t1_wh"] = (0, int(time.time()))
        await c.async_refresh()
        self.assertEqual(c.status, "tariff")
        self.assertIsNone(c.data.t1_wh)
        self.assertEqual(c.data.t2_wh, 20200)
        self.assertEqual(c.data.imported_wh, 1234567)

    async def test_large_increase_after_long_outage_is_valid(self):
        entry = await self.add()
        c = entry.runtime_data
        c._counters = {k: (v, t - 7200) for k, (v, t) in c._counters.items()}
        self.meter.imported += 40000
        await c.async_refresh()
        self.assertTrue(c.last_update_success)

    async def test_tariff_placeholder_after_restart_is_unknown(self):
        entry = await self.add()
        registry = er.async_get(self.hass)
        tariff = "sensor.powerfox_lan_netzbezug_tarif_1"
        registry.async_update_entity(tariff, disabled_by=None)
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self.hass.async_block_till_done()
        self.assertEqual(self.values()[tariff].state, "unavailable")
        self.meter.obis = True
        entry.runtime_data.client._retry_at = 0
        await entry.runtime_data.async_refresh()
        self.assertEqual(self.values()[tariff].state, "10.1")

    async def test_reject_untrusted_discovery(self):
        self.assertEqual((await self.discovery("8.8.8.8"))["type"], "abort")
        self.assertFalse(self.meter.calls)
        self.assertEqual((await self.discovery())["type"], "abort")
        self.meter.box = "020000000001"
        form = await self.discovery()
        self.meter.box = "020000000002"
        result = await self.flow.async_configure(form["flow_id"], {})
        self.assertEqual(result["reason"], "wrong_device")

    async def test_options_and_legacy_id(self):
        entry = await self.add()
        old = self.identities(entry)
        self.assertIsNone(entry.unique_id)
        self.meter.box = "02-00-00-00-00-01"
        manager = self.hass.config_entries.options
        form = await manager.async_init(entry.entry_id)
        result = await manager.async_configure(form["flow_id"], {"scan_interval": 12})
        self.assertEqual(result["type"], "create_entry")
        await self.hass.async_block_till_done()
        self.assertEqual(entry.unique_id, "020000000001")
        self.assertEqual(entry.runtime_data.update_interval.total_seconds(), 12)
        self.assertEqual(self.identities(entry), old)
        self.assertIn(f"{entry.entry_id}_grid_power", old)

    async def test_box_guard(self):
        self.meter.box = "020000000001"
        entry = await self.add()
        result = await self.flow.async_configure(
            await self.start(), {"host": "192.168.1.52"}
        )
        self.assertEqual(result["reason"], "already_configured")
        self.meter.box = "020000000002"
        form = await self.flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
        )
        result = await self.flow.async_configure(
            form["flow_id"], {"host": "192.168.1.52"}
        )
        self.assertEqual(result["errors"]["base"], "wrong_device")
        self.assertEqual(entry.data["host"], HOST)
        coordinator = entry.runtime_data
        coordinator._next_check = 0
        with self.assertLogs(level="ERROR"):
            await coordinator.async_refresh()
        self.assertFalse(coordinator.last_update_success)
        self.assertEqual(coordinator.status, "identity")

    async def test_obis_and_optional_entities(self):
        self.meter.obis = True
        entry = await self.add()
        ids = self.identities(entry)

        def entity(key):
            return ids[f"{entry.entry_id}_{key}"]

        states = self.values()
        self.assertEqual(states[entity("quality")].state, "obis")
        self.assertEqual(states[entity("signal")].state, "-51")
        self.assertEqual(states[entity("grid_power")].state, "-241")
        self.assertNotIn("tnerruc", [r["params"]["key"] for r in self.meter.requests])
        registry = er.async_get(self.hass)
        for key in ("tariff_1", "tariff_2", "last_reading"):
            self.assertNotIn(entity(key), states)
            registry.async_update_entity(entity(key), disabled_by=None)
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self.hass.async_block_till_done()
        states = self.values()
        self.assertEqual(float(states[entity("tariff_1")].state), 10.1)
        self.assertEqual(float(states[entity("tariff_2")].state), 20.2)
        self.assertEqual(
            states[entity("last_reading")].attributes["device_class"], "timestamp"
        )
        self.meter.signal = ""
        entry.runtime_data._next_check = 0
        await entry.runtime_data.async_refresh()
        self.assertEqual(self.values()[entity("signal")].state, "unavailable")
        self.assertEqual(self.values()[entity("grid_power")].state, "-241")

    async def test_switch_format_and_recover(self):
        self.meter.obis = True
        entry = await self.add()
        c = entry.runtime_data
        self.meter.obis = False
        self.meter.imported += 10
        await c.async_refresh()
        self.assertEqual(c.data.source, "compact")
        self.assertEqual(c.status, "compact")
        self.assertIsNone(c.data.t1_wh)
        self.assertEqual(
            self.values()["sensor.powerfox_lan_netzbezug"].state, "1234.577"
        )
        self.meter.obis = True
        before = len(self.meter.calls)
        await c.async_refresh()
        self.assertEqual(len(self.meter.calls), before + 1)
        self.assertEqual(c.data.source, "compact")
        c.client._retry_at = 0
        await c.async_refresh()
        self.assertEqual(c.status, "obis")
        self.assertEqual(c.data.t1_wh, 10100)

    async def test_obis_export_regression(self):
        self.meter.obis = True
        entry = await self.add()
        c = entry.runtime_data
        self.meter.exported -= 10
        with self.assertLogs(level="ERROR"):
            await c.async_refresh()
        self.assertFalse(c.last_update_success)
        self.assertEqual(c.status, "decreased")
        self.assertEqual(c.data.exported_wh, 11234)
        self.meter.exported += 11
        await c.async_refresh()
        self.assertTrue(c.last_update_success)
        self.assertEqual(c.status, "obis")

    async def test_stale_obis_and_compact(self):
        self.meter.obis = True
        entry = await self.add()
        self.meter.age = 300
        with self.assertLogs(level="ERROR"):
            await entry.runtime_data.async_refresh()
        self.assertEqual(entry.runtime_data.status, "stale")
        self.assertEqual(
            [r["params"]["key"] for r in self.meter.requests[-2:]],
            ["atad_tsetal", "tnerruc"],
        )
        self.assertEqual(
            self.values()["sensor.powerfox_lan_netzleistung"].state, "unavailable"
        )
        self.meter.age = 0
        await entry.runtime_data.async_refresh()
        self.assertEqual(entry.runtime_data.status, "obis")

    async def test_clock_and_rssi_cadence(self):
        entry = await self.add()
        c = entry.runtime_data
        self.meter.signal = "-72"
        before = len(self.meter.calls)
        await c.async_refresh()
        self.assertEqual(c.signal, -51)
        self.assertEqual(len(self.meter.calls), before + 1)
        c._next_check = 0
        await c.async_refresh()
        self.assertEqual(c.signal, -72)
        self.assertEqual(
            [x["params"]["key"] for x in self.meter.requests[-3:]],
            ["box_id", "wifi_rssi", "tnerruc"],
        )

    async def test_configured_reader_never_loses_binding(self):
        self.meter.box = "020000000001"
        entry = await self.add()
        coordinator = entry.runtime_data
        self.meter.box = ""
        coordinator._next_check = 0
        self.meter.watts = 999
        for _ in range(2):
            await coordinator.async_refresh()
            self.assertEqual(coordinator.status, "identity")
            # Bridge with verified values only, never with unverified ones.
            self.assertEqual(coordinator.data.watts, -241)
            self.assertTrue(coordinator.last_update_success)
        with self.assertLogs(level="ERROR"):
            await coordinator.async_refresh()
        self.assertFalse(coordinator.last_update_success)
        self.assertEqual(entry.unique_id, "020000000001")
        self.meter.box = "020000000001"
        await coordinator.async_refresh()
        self.assertTrue(coordinator.last_update_success)

    async def test_upgrade_renames_only_generated_titles(self):
        """Simulate the previous name at registration, then reload the same entry."""
        with (
            patch(f"custom_components.{DOMAIN}.config_flow.NAME", "PowerOpti LAN"),
            patch(f"custom_components.{DOMAIN}.sensor.ID_PREFIX", "poweropti_lan"),
            patch(f"custom_components.{DOMAIN}.sensor.NAME", "PowerOpti LAN"),
            patch(f"custom_components.{DOMAIN}.NAME", "PowerOpti LAN"),
        ):
            entry = await self.add()
        old_ids = self.identities(entry)
        self.assertEqual(entry.title, f"PowerOpti LAN ({HOST})")
        self.assertIn("sensor.poweropti_lan_netzleistung", old_ids.values())
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        await self.hass.async_block_till_done()
        self.assertEqual(entry.title, f"LAN Meter für Poweropti ({HOST})")
        self.assertEqual(self.identities(entry), old_ids)
        self.assertEqual(
            self.values()["sensor.poweropti_lan_netzleistung"].state, "-241"
        )
        devices = dr.async_entries_for_config_entry(
            dr.async_get(self.hass), entry.entry_id
        )
        self.assertEqual([device.name for device in devices], ["LAN Meter für Poweropti"])
        self.hass.config_entries.async_update_entry(entry, title="Zähler Garage")
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        await self.hass.async_block_till_done()
        self.assertEqual(entry.title, "Zähler Garage")
        self.assertEqual(self.identities(entry), old_ids)

    async def test_upgrade_from_powerfox_lan_keeps_ids(self):
        with (
            patch(f"custom_components.{DOMAIN}.config_flow.NAME", "Powerfox LAN"),
            patch(f"custom_components.{DOMAIN}.sensor.NAME", "Powerfox LAN"),
            patch(f"custom_components.{DOMAIN}.NAME", "Powerfox LAN"),
        ):
            entry = await self.add()
        old_ids = self.identities(entry)
        self.assertEqual(entry.title, f"Powerfox LAN ({HOST})")
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        await self.hass.async_block_till_done()
        self.assertEqual(entry.title, f"LAN Meter für Poweropti ({HOST})")
        self.assertEqual(self.identities(entry), old_ids)
        state = self.values()["sensor.powerfox_lan_netzbezug"]
        self.assertEqual(state.name, "LAN Meter für Poweropti Netzbezug")

    async def test_optional_migration_and_collision(self):
        with patch(f"custom_components.{DOMAIN}.sensor.ID_PREFIX", "poweropti_lan"):
            entry = await self.add()
        reg = er.async_get(self.hass)
        before = self.identities(entry)
        reg.async_update_entity("sensor.poweropti_lan_netzbezug", new_entity_id="sensor.mein_bezug")
        blocked = "sensor.powerfox_lan_einspeisung"
        self.hass.states.async_set(blocked, "0")
        manager = self.hass.config_entries.options

        async def run():
            form = await manager.async_init(entry.entry_id)
            return await manager.async_configure(form["flow_id"], {"scan_interval": 5, "migrate_ids": True})

        self.assertEqual((await run())["reason"], "target_taken")
        self.assertIsNotNone(reg.async_get("sensor.poweropti_lan_netzleistung"))
        self.hass.states.async_remove(blocked)
        self.assertEqual((await run())["type"], "create_entry")
        await self.hass.async_block_till_done()
        after = self.identities(entry)
        self.assertEqual(before.keys(), after.keys())
        for uid, old in before.items():
            expected = "sensor.mein_bezug" if uid.endswith("_import_energy") else old.replace("poweropti_", "powerfox_")
            self.assertEqual(after[uid], expected)
        self.assertNotIn("migrate_ids", entry.options)
