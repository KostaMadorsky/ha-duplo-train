# LEGO DUPLO Train for Home Assistant

A custom integration for the Bluetooth DUPLO interactive trains (10427 Interactive Adventure Train, 10428 Big Interactive Community Train). It connects through Home Assistant's Bluetooth stack, so any ESPHome Bluetooth proxy with active connections can reach the train, and the connection follows the train between proxies.

## How it works

- **Discovery.** Home Assistant discovers a train when it's awake and advertising. Each train is its own config entry and device.
- **Connection.** While its **Home Assistant control** switch is on, the integration connects whenever the train advertises: after it's switched on or woken with the button on top. It stays connected until the train goes to sleep, then reconnects the next time it wakes.
- **Bonding.** The 2024+ hub ignores every command until the Bluetooth link is bonded. The integration calls `pair()` after each connection. ESPHome proxies support this when `bluetooth_proxy: active: true` is set. The bond is stored on the proxy, so the first connection through each proxy takes a few seconds longer.
- **The LEGO app.** The train accepts one connection at a time. To use the app, turn **Home Assistant control** off first.

## Entities

| Entity | What it does |
|---|---|
| `number.<train>_speed` | -100 to 100 %. Negative drives backwards. Shows the last speed set. |
| `button.<train>_stop` | Speed 0. |
| `button.<train>_horn` | Horn, through the LED/horn port the official app uses. |
| `button.<train>_steam`, `_brake`, `_station_departure`, `_water_refill` | Built-in sounds. |
| `select.<train>_light` | Front light colour, or off. Shows the last colour set. |
| `sensor.<train>_battery` | Battery %, pushed by the train. Readings taken while it's moving are ignored, because the voltage sags under load. Keeps the last reading while the train sleeps and across restarts. |
| `binary_sensor.<train>_battery_low` | On when the hub raises its own low-voltage alert, or the battery is at 20 % or less. |
| `sensor.<train>_measured_speed` | The speedometer's raw reading, once the hub offers a `SPEED` mode. |
| `event.<train>_tile` | Fires once per coloured action tile the train drives over. The event type is the colour; `value` is the raw reading. |
| `sensor.<train>_last_tile` | The last tile's colour. |
| `binary_sensor.<train>_connectivity` | Whether Home Assistant is connected. |
| `switch.<train>_home_assistant_control` | Off disconnects and stops reconnecting. |

The controls are unavailable while the train isn't connected. Add as many trains as you like: each is its own device.

## Colour tiles

No public project has decoded the new hub's colour sensor yet. The integration finds it at runtime:

1. When it connects, it asks the hub for each attached port's modes and their names.
2. It subscribes to the port mode whose name contains `TAG`. If there isn't one, it uses a mode named `COLOR`. It subscribes to `SPEED` for the speedometer.
3. It maps readings with LEGO's standard colour indices (3 blue, 6 green, 7 yellow, 9 red, 10 white, 255 none).

To check or fix the mapping, drive over each tile and then download the device's diagnostics. They include every port and mode name, what was subscribed, each port's last value, and the last 200 frames in both directions. Debug logging shows the same frames live:

```yaml
logger:
  logs:
    custom_components.duplo_train: debug
```

## Protocol status

| Feature | Status |
|---|---|
| Motor, LED colours, horn on port 0x34, battery | Byte-identical to two working 10427 controllers |
| Sounds on speaker port 0x01 (steam and brake ids from the 10427 bridge; station departure and water refill from the older train) | Unverified on the new hub |
| Colour tiles, speedometer | Discovered from mode names at runtime; unverified |
| 10428 | Expected to use the same hub as 10427; unverified |

Sources: [micschr0/duplo-train-10427-ble2mqtt](https://github.com/micschr0/duplo-train-10427-ble2mqtt) and [stasfeelin/duplo-train](https://github.com/stasfeelin/duplo-train) (both MIT), and LEGO's [Wireless Protocol 3.0 specification](https://lego.github.io/lego-ble-wireless-protocol-docs/).

## Install

Copy `custom_components/duplo_train` to `<config>/custom_components/`, restart Home Assistant, wake the train, then accept the discovered **LEGO DUPLO Train**, or add it from Settings → Devices & services.

## Tests

```bash
py -3.13 -m unittest discover -s tests
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/repo" -w /tmp --entrypoint python \
  ghcr.io/home-assistant/home-assistant:2026.11.0 /repo/tests/ha/sim_train.py
```

The first runs the frame and parser tests. The second drives the connection logic with a fake Bluetooth client inside the Home Assistant image.
