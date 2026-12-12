# LEGO DUPLO Train for Home Assistant

A custom integration for the Bluetooth DUPLO interactive trains (10427 Interactive Adventure Train, 10428 Big Interactive Community Train) and their action tiles. It connects through Home Assistant's Bluetooth stack, so any ESPHome Bluetooth proxy with active connections can reach the train, and the connection follows the train between proxies. Add as many trains as you like: each is its own device.

## How it works

- **Discovery.** Home Assistant discovers a train when it's awake and advertising.
- **Changing addresses.** A train advertises a new random Bluetooth address every time it's switched on. Discovery connects briefly and reads the train's permanent address (hub property `0x0D`). A train that's already set up then moves to its new address on its own, keeping its entities, instead of being offered again. A train added before v0.4.0 is offered once more after its next power-on: choose its existing name to link it.
- **Connection.** While its **Home Assistant control** switch is on, the integration connects whenever the train advertises: after it's switched on or woken with the button on top. It stays connected until the train goes to sleep, then reconnects the next time it wakes.
- **Bonding.** The hub ignores every command until the Bluetooth link is bonded. The integration calls `pair()` after each connection. ESPHome proxies support this when `bluetooth_proxy: active: true` is set. The bond is stored on the proxy, so the first connection through each proxy takes a few seconds longer.
- **The LEGO app.** The train accepts one connection at a time. To use the app, turn **Home Assistant control** off first.

## Entities

| Entity | What it does |
|---|---|
| `number.<train>_speed` | -100 to 100 %. Negative drives backwards. Shows the motor power the hub reports, so it follows a push by hand (the hub then runs at 69 %) and the tile routines; before the first report it shows the last speed set. |
| `button.<train>_stop` | Speed 0. |
| `button.<train>_horn` | Horn. |
| `number.<train>_volume` | Speaker volume for the horn and the tiles' sounds, 0 to 100 % in 5 % steps (configuration). It's a setting of the train itself, read when Home Assistant connects; trains come set to 50 %. |
| `select.<train>_light` | Front light colour, or off. Shows the last colour set. |
| `event.<train>_tile` | Fires once per action tile the train drives over. The event type is the tile; `code` is the reader's raw value. |
| `sensor.<train>_last_tile` | The last tile read. |
| `sensor.<train>_battery` | Battery %, pushed by the train. Readings taken while it's moving are ignored, because the voltage sags under load. Keeps the last reading while the train sleeps and across restarts. |
| `binary_sensor.<train>_battery_low` | On when the hub raises its own low-voltage alert, or the battery is at 20 % or less. |
| `sensor.<train>_voltage` | Battery voltage (diagnostic). |
| `sensor.<train>_motor` | The motor power the hub is applying, including its own tile routines (diagnostic). |
| `sensor.<train>_measured_speed` | The speedometer, -100 to 100 %. |
| `binary_sensor.<train>_connectivity` | Whether Home Assistant is connected. |
| `switch.<train>_home_assistant_control` | Off disconnects and stops reconnecting. |

The controls are unavailable while the train isn't connected. The hub has no speaker port, so the only sound Home Assistant can play is the horn; the train plays its other sounds itself for each tile.

## Action tiles

Measured on a real train on 2026-12-12. The train reads a tile only while it's moving, and reports a new code only when it changes, so the same tile twice in a row fires one event.

| Event type | Tile | Set | Code | What the train does by itself |
|---|---|---|---|---|
| `lights` | White, light bulb | 10425 tunnel | 1 | White headlights and a sound; pauses about 3 s, then carries on |
| `stop` | Red, stop sign | 10426 bridge | 21 | Stops with red lights, backs up about three track pieces, plays a sound, then speeds up and carries on |
| `house` | Coral, house | 10427 | 353 | Stops with a sound; whether it carries on is unconfirmed |
| `tree` | Lime, tree | 10427 | 119 | Stops with a sound; whether it carries on is unconfirmed |
| `star` | Purple, star | 10427, 10428 | 324 | Plays the action chosen in the app (a recording, for example), then carries on |
| `clock` | Orange, clock | 10428 | 402 | Stops and waits with red lights and a sound; whether it carries on is unconfirmed |
| `wrench` | Yellow, wrench | 10428 | 191 | Repair: stops and rocks back and forth; whether it carries on is unconfirmed |
| `lightning` | Green, lightning | 10428 | 37 | Charging: slows to a stop, pauses about 3 s, then carries on |
| `water` | Blue, water drop | 10428 | 321 | Wash: rocks back and forth five times, then carries on |

Any other code fires `unknown` with its `code`. The tile routine takes over the motor; an automation can send a new speed afterwards. "Unconfirmed" rows were seen on a short track that ended before the train could show whether it carries on.

## Protocol notes

The hub (advertised system type `0x21`) reports these ports:

| Port | Type | Modes | Use |
|---|---|---|---|
| `0x32` | `0x29` | POWER, SPEED | Drive motor: `08 00 81 32 11 51 00 <int8>` |
| `0x33` | `0x5B` | TAG | Tile reader. Reports itself as output-only, but subscribing to mode 0 delivers a u16 code per tile |
| `0x34` | `0x5A` | VERS, EVENTS, DEBUG | LED (`0b 00 81 34 11 51 01 04 01 <colour> 00`) and horn (`… 07 01 00 00`). EVENTS (mode 1) reports `01 a0 <100 + motor power>` |
| `0x35` | `0x14` | VLT L, VLT S | Battery voltage in mV |
| `0x36` | `0x2C` | SPEED, COUNT, VELO | Speedometer, int8 % |

There is no speaker port `0x01`: writes to it return error `0x06`.

Hub property `0x12` is the speaker volume, 0 to 100 (`0x32`, 50 %, out of the box): set it with `06 00 01 12 01 <volume>` and read it with `05 00 01 12 05`, which the hub answers with `06 00 01 12 06 <volume>`. It changes how loud the horn and the tiles' sounds are. The hub also offers TI's firmware-update (OAD) service `f000ffc0-0451-4000-b000-000000000000`; the integration never touches it.

Sources: [micschr0/duplo-train-10427-ble2mqtt](https://github.com/micschr0/duplo-train-10427-ble2mqtt) and [stasfeelin/duplo-train](https://github.com/stasfeelin/duplo-train) (both MIT) for the motor, light and horn frames; [codecat's 2025 train notes](https://codecat.io/projects/lego-train/train-2025/) for the TAG port; LEGO's [Wireless Protocol 3.0 specification](https://lego.github.io/lego-ble-wireless-protocol-docs/).

## Train cab card

The integration ships a Lovelace card, loaded automatically on every dashboard. Add it from the card picker (**DUPLO train cab**) and choose the train in its editor, or in YAML:

```yaml
type: custom:duplo-train-card
device: <device id>
```

One card controls one train; add a card per train. It shows:

- a speedometer: the large number is POWER, what the motor is given; SPEED below it is how fast the wheels actually turn (the train's speedometer), which lags behind under load
- a throttle lever in 5 % steps, with ▲ +5 and ▼ −5 buttons. The speed is sent while the lever moves (at most every 200 ms), so the train speeds up as you drag. The lever follows the train when it's pushed by hand or a tile changes its speed
- STOP and HORN buttons and the headlight colours
- a ⚙ button next to the lights at the top, which opens the train's settings: the volume, with − and + buttons in 5 % steps, and TRY, which sounds the horn so you can hear it
- the last five tiles: the latest on the right, larger, with its name and how long ago it was read underneath, and the four before it to its left, on phones too. Earlier tiles come from the tile event's history (the last 7 days)
- the battery. The bar and the Battery light at the top are green above 40 %, orange to 21 %, and red at 20 % or a low-voltage alert, when the light blinks

The controls are greyed out while the train is asleep; the **Home Assistant control** switch always works.

![Driving](docs/previews/cab-driving-560.png) ![Asleep](docs/previews/cab-asleep-420.png) ![Settings](docs/previews/cab-settings-420.png)

## Recorded sounds

The star tile plays whatever was chosen for it in the LEGO app, including a recording of your voice. Home Assistant can't record or upload sounds yet: the upload isn't documented and hasn't been captured. The other tiles' routines are in the train's firmware and can't be changed.

## Diagnostics

The device's diagnostics download includes the attached ports and their last values, and the last 200 frames in both directions. Debug logging shows the same frames live:

```yaml
logger:
  logs:
    custom_components.duplo_train: debug
```

## Install

Copy `custom_components/duplo_train` to `<config>/custom_components/`, restart Home Assistant, wake the train, then accept the discovered **LEGO DUPLO Train**, or add it from Settings → Devices & services.

## Tests

```bash
py -3.13 -m unittest discover -s tests
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/repo" -w /tmp --entrypoint python \
  ghcr.io/home-assistant/home-assistant:2026.11.0 /repo/tests/ha/sim_train.py
```

The first runs the frame and parser tests. The second drives the connection logic with frames captured from a real train, inside the Home Assistant image. `tests/ha/sim_flow.py`, run the same way, checks that discovery follows a train to its new address.
