# PowerOpti LAN · 1.0.0

A community integration for compatible PowerOpti electricity meters. All three entities share one local request every five seconds. The request works without an API key, user account, MQTT broker or YAML configuration.

## Install

To install through HACS, add this GitHub repository as a custom repository of type **Integration**. Download **PowerOpti LAN**, restart Home Assistant and continue with step 3 below.

For manual installation, follow all four steps.

1. Choose **Code → Download ZIP** on GitHub. Extract the archive. Copy only `custom_components/poweropti_lan` into the `custom_components` directory next to your Home Assistant `configuration.yaml`, keeping the existing integrations intact. The folder directly inside `custom_components` must be called `poweropti_lan`.
2. On Home Assistant OS, verify that `/config/custom_components/poweropti_lan/manifest.json` exists. Restart Home Assistant when a brief interruption is convenient.
3. Go to **Settings → Devices & services → Add integration → PowerOpti LAN**.
4. Enter the private IPv4 address of the device, for example `192.168.1.50`. Home Assistant verifies a fresh reading before saving the entry.

| Sensor | Unit | Meaning |
| --- | --- | --- |
| Grid power | W | Positive for import, negative for export |
| Grid import | kWh | Cumulative energy received from the grid |
| Grid export | kWh | Cumulative energy delivered to the grid |

The power entity also exposes `bezug_kwh` and `einspeisung_kwh`. You can select the energy sensors in the Energy dashboard after checking the readings against your meter. Avoid counting both local and cloud sensors for the same energy. Existing dashboards, billing settings and historical entity data stay unchanged.

## Operation

Home Assistant needs local HTTP access on TCP port 80. Keep the meter off the public internet. The device may contact the manufacturer independently. A clock more than 30 seconds behind or 5 seconds ahead causes readings to be rejected. Check clock synchronization after a power outage.

The interface is unofficial and firmware-dependent. The setup checks for an eight-field response. The protocol is discussed in [EVCC issue 37009](https://github.com/evcc-io/evcc/issues/37009). The integration does not require EVCC. Automated tests use a simulated meter and Home Assistant Core 2026.2.3 and 2026.12.2.

Use **Reconfigure** on the existing entry after an address change. The packet provides no verified serial number. Reserve the device address in your router and use a separate entry for a replacement meter. Connection failures mark entities unavailable and trigger automatic retries. To uninstall, remove any references you have created, remove the entry and delete the integration directory after the last entry is removed.
