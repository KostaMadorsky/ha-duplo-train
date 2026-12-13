# LEGO DUPLO Train for Home Assistant

<img src="custom_components/duplo_train/brand/icon.png" alt="" width="96" align="right">

A custom integration for the Bluetooth DUPLO interactive trains (10427 Interactive Adventure Train, 10428 Big Interactive Community Train) and their action tiles. It connects through Home Assistant's Bluetooth stack, so any ESPHome Bluetooth proxy with active connections can reach the train, and the connection follows the train between proxies. Add as many trains as you like: each is its own device.

## How it works

- **Discovery.** Home Assistant discovers a train when it's awake and advertising.
- **Changing addresses.** A train advertises a new random Bluetooth address every time it's switched on. Discovery connects briefly and reads the train's permanent address (hub property `0x0D`). A train that's already set up then moves to its new address on its own, keeping its entities, instead of being offered again. Its device keeps only the current address, so the device page doesn't collect old ones. A train added before v0.4.0 is offered once more after its next power-on: choose its existing name to link it.
- **Connection.** While its **Home Assistant control** switch is on, the integration connects whenever the train advertises: after it's switched on or woken with the green button underneath it, between the wheels. It stays connected until the train goes to sleep, then reconnects the next time it wakes.
- **Bonding.** The hub ignores every command until the Bluetooth link is bonded. The integration calls `pair()` after each connection. ESPHome proxies support this when `bluetooth_proxy: active: true` is set. The bond is stored on the proxy, so the first connection through each proxy takes a few seconds longer.
- **The LEGO app.** The train accepts one connection at a time. To use the app, turn **Home Assistant control** off first.

## Entities

| Entity | What it does |
|---|---|
| `number.<train>_speed` | -100 to 100 %. Negative drives backwards. Shows the motor power the hub reports, so it follows a push by hand (the hub then runs at 69 %) and the tile routines; before the first report it shows the last speed set. |
| `button.<train>_stop` | Speed 0. |
| `button.<train>_horn` | Horn. |
| `button.<train>_reconnect` | Drops the connection and connects again straight away. Works while disconnected; needs Home Assistant control on. |
| `number.<train>_volume` | Speaker volume for the horn and the tiles' sounds, 0 to 100 % in 5 % steps (configuration). It's a setting of the train itself, read when Home Assistant connects; trains come set to 50 %. |
| `select.<train>_light` | Front light colour, or off. Shows the last colour set. |
| `select.<train>_purple_tile` | What the purple (star) tile plays: Default, Beach, Café, Lullaby, Birthday, Weather change or My sound (configuration). The train reports it whenever it changes. Its attributes are for sending sounds from Home Assistant, which is turned off (see Recorded sounds). |
| `select.<train>_train_colour` | The train's body colour: None, Yellow, Green, Red, Blue, Orange, Purple or Pink (configuration). Chosen when the train is added, and stored in Home Assistant, not on the train. The cab card tints itself with it; None keeps the card grey. A train added before v0.9.0 starts with the colour its name mentions ("DUPLO Train - Yellow"), otherwise None. |
| `event.<train>_tile` | Fires once per action tile the train drives over. The event type is the tile; `code` is the reader's raw value. |
| `sensor.<train>_last_tile` | The last tile read. |
| `sensor.<train>_battery` | Battery %, pushed by the train. Readings taken while it's moving are ignored, because the voltage sags under load. Keeps the last reading while the train sleeps and across restarts. |
| `binary_sensor.<train>_battery_low` | On when the hub raises its own low-voltage alert, or the battery is at 20 % or less. |
| `sensor.<train>_voltage` | Battery voltage (diagnostic). |
| `sensor.<train>_motor` | The motor power the hub is applying, including its own tile routines (diagnostic). |
| `sensor.<train>_measured_speed` | The speedometer, -100 to 100 %. It reports only changes, so after connecting it shows 0 once the motor reports it's stopped, and the real speed once the train moves. |
| `binary_sensor.<train>_connectivity` | Whether Home Assistant is connected. |
| `switch.<train>_home_assistant_control` | Off disconnects and stops reconnecting. |

The controls are unavailable while the train isn't connected. The hub has no speaker port and no command to play a sound, so the only sound Home Assistant can play on demand is the horn; the train plays its other sounds itself for each tile, and a custom sound only on the purple tile.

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

Hub property `0x12` is the speaker volume, 0 to 100 (`0x32`, 50 %, out of the box): set it with `06 00 01 12 01 <volume>` and read it with `05 00 01 12 05`, which the hub answers with `06 00 01 12 06 <volume>`. It changes how loud the horn and the tiles' sounds are. Port `0x34` mode 1 (EVENTS) reports the purple tile's sound as `02 a0 <sound> 00`; `0b 00 81 34 11 51 01 06 01 <sound> 00` sets it (0 Default, 1 Beach, 2 Café, 3 Lullaby, 4 Birthday, 5 Weather change, 6 custom sound).

A custom sound goes to the train over TI's OAD service `f000ffc0-0451-4000-b000-000000000000`, the way the LEGO app sends one (captured from the app on 2026-12-12):

1. LWP3 `0b 00 81 34 11 51 01 05 01 fe ca`, then boot mode `0c 00 10` + `LPF2-Boot`. The hub answers with hub action `0x32` and stays connected.
2. On the control point `ffc5`: `10` (answer `10 09 04 16 ff`), then `01`, which answers with the block size (`01 f4 00`, 244).
3. The 22-byte image identify on `ffc1` (answer `00`), then `03` on `ffc5`.
4. The hub asks for each block with `12 00 <block, u32>` on `ffc5`, and again after 0.5 s if one is lost. Each block goes to `ffc2` as the block number (u32) and 240 bytes of the image. `12 0e …` means it has the whole image.
5. `04` (answer `04 00`) and `05` (answer `05 05`) on `ffc5`, then the purple tile set to 6.

The image is a TI OAD image (`LEGO 33`, image type `0x11`) with a CRC32 of everything from byte 12, a security segment that is the same in every image the app sends, an asset table, and the audio: unsigned 8-bit mono PCM at 22,050 Hz, at most 5 s, padded to 128 samples. `sound.py` rebuilds the app's image byte for byte. Every write, including the blocks, is a write without response.

Sources: [micschr0/duplo-train-10427-ble2mqtt](https://github.com/micschr0/duplo-train-10427-ble2mqtt) and [stasfeelin/duplo-train](https://github.com/stasfeelin/duplo-train) (both MIT) for the motor, light and horn frames; [codecat's 2025 train notes](https://codecat.io/projects/lego-train/train-2025/) for the TAG port; LEGO's [Wireless Protocol 3.0 specification](https://lego.github.io/lego-ble-wireless-protocol-docs/).

## Train cab card

The integration ships a Lovelace card, loaded automatically on every dashboard. Add it from the card picker (**DUPLO train cab**) and choose the train in its editor, or in YAML:

```yaml
type: custom:duplo-train-card
device: <device id>
```

One card controls one train; add a card per train. Its roof, number plate and a faint wash at the top take the train's colour (**Train colour** on the device page), so it's clear which train a card drives. It shows:

- a speedometer: the large number is POWER, what the motor is given; SPEED below it is how fast the wheels actually turn (the train's speedometer), which lags behind under load
- a throttle lever in 5 % steps, with ▲ +5 and ▼ −5 buttons. The speed is sent while the lever moves (at most every 200 ms), so the train speeds up as you drag. Near the centre there's a dead zone, about 10 px of travel each way (10 % of the lever's half-travel), where the lever means stop: brushing it doesn't jerk a stopped train backwards, and let go there it springs back to the centre. Past the zone the speeds start at 5 %, and the rest of the travel covers 5 to 100 %. ▲ and ▼ still step 5 % at a time. The lever follows the train when it's pushed by hand or a tile changes its speed
- STOP and HORN buttons and the headlight colours
- a slim volume line under the name plate, always visible: − and + in 5 % steps, or drag the slider
- **Purple tile**: a row of icons for what the star tile plays (Default, Beach, Café, Lullaby, Birthday, Weather change, My sound), with the chosen one named next to the heading
- the last five tiles: the latest on the right, larger, with its name and how long ago it was read underneath, and the four before it to its left, on phones too. Earlier tiles come from the tile event's history (the last 7 days)
- the battery. The bar and the Battery light at the top are green above 40 %, orange to 21 %, and red at 20 % or a low-voltage alert, when the light blinks

The controls are greyed out while the train is asleep; the **Home Assistant control** switch always works, and **Reconnect** next to it (an icon on narrow cards) drops the connection and connects again, the same as turning the switch off and on. When the connection has dropped, the banner at the top has its own Reconnect button and says why a reconnect failed.

![Driving](docs/previews/cab-driving-560.png) ![Asleep](docs/previews/cab-asleep-420.png) ![Driving on a phone](docs/previews/cab-driving-360.png) ![Reconnect failed](docs/previews/cab-reconnect-failed-420.png)

![Train colours](docs/previews/tints.png)

## Recorded sounds

The train keeps one custom sound and plays it on the purple tile when that's set to My sound. **Record and upload custom sounds with the LEGO DUPLO app.**

Home Assistant can send sounds too (`sound.py`, `library.py`, `DuploTrain.async_upload_sound`, and a hidden sound library in the card), but it's turned off (`SOUND_UPLOAD_ENABLED` in `const.py`, `SOUND_UPLOAD` in the card) because **a failed send can leave the train unusable**. On 2026-12-13 two uploads straight from a PC worked, but sends through Home Assistant's ESPHome Bluetooth proxy never finished. They left both trains in update mode: no sounds, the light blinking, and the LEGO app offering an update. The app's update repaired both trains. `const.py` lists what was found and what's needed before turning it back on.

The library's built-in train sounds are cut from freely licensed recordings on Wikimedia Commons; [sounds/CREDITS.md](custom_components/duplo_train/sounds/CREDITS.md) lists each recording, its author and licence. `tools/make_sounds.py` rebuilds them from the downloaded recordings (`tools/fetch_commons.py`). The other tiles' routines are in the train's firmware and can't be changed.

## Diagnostics

The device's diagnostics download includes the attached ports and their last values, and the last 200 frames in both directions. Debug logging shows the same frames live:

```yaml
logger:
  logs:
    custom_components.duplo_train: debug
```

## Icon

`brand/icon.png` and `icon@2x.png` give the integration its icon in Home Assistant 2026.3 and later: two toy trains, green and yellow, side by side on their tracks. The owner supplied the picture; it isn't LEGO artwork.

## Bluetooth proxies

The train is only as responsive as its Bluetooth link. **Use ESP32-based ESPHome Bluetooth proxies** near where the trains run, with active connections turned on:

```yaml
esp32:
  framework:
    type: esp-idf

bluetooth_proxy:
  active: true
```

- **A flaky link makes for a poor experience.** Commands arrive late or get lost, readings such as the speedometer go missing, and the train drops out and reconnects. Put a proxy close to the track, ideally in the same room. Proxies wired by Ethernet are more reliable than Wi-Fi ones, because on an ESP32 Wi-Fi and Bluetooth share one radio.
- **Have enough proxies.** A connected train holds one of its proxy's connection slots the whole time it's awake, and a proxy reliably holds about **3 connected devices**. Count everything else that connects through the same proxy too, such as locks or other Bluetooth gadgets. If a proxy is full, the train can't connect through it, so add a proxy rather than adding trains to a busy one. The Bluetooth integration's diagnostics (Settings → Devices & services → Bluetooth → ⋮ → Download diagnostics) list each proxy's free slots.
- A Bluetooth adapter on the Home Assistant machine itself works too, if the track is close to it.

## Install

Needs Home Assistant 2026.11 or later, and a Bluetooth proxy or adapter in range of the train (see above).

**With HACS** (recommended):

1. In HACS, open the ⋮ menu → **Custom repositories**, add `https://github.com/KostaMadorsky/ha-duplo-train` with type **Integration**.
2. Find **LEGO DUPLO Train** in HACS, download it, and restart Home Assistant.
3. Wake the train with the green button underneath the train, between the wheels, then accept the discovered **LEGO DUPLO Train** under Settings → Devices & services, or add it there yourself.

HACS offers each new release as an update.

**By hand:** copy `custom_components/duplo_train` from the [latest release](https://github.com/KostaMadorsky/ha-duplo-train/releases/latest) to `<config>/custom_components/`, restart Home Assistant, and add the train as above.

## License

MIT, see [LICENSE](LICENSE). The train sounds keep their own licenses, listed in [CREDITS.md](custom_components/duplo_train/sounds/CREDITS.md).

LEGO and DUPLO are trademarks of the LEGO Group, which does not sponsor, authorize or endorse this project. It's an independent, unofficial integration.

## Tests

```bash
py -3.13 -m unittest discover -s tests
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/repo" -w /tmp --entrypoint python \
  ghcr.io/home-assistant/home-assistant:2026.12.2 /repo/tests/ha/sim_train.py
```

The first runs the frame and parser tests. The second drives the connection logic with frames captured from a real train, inside the Home Assistant image. `tests/ha/sim_flow.py`, run the same way, checks that discovery follows a train to its new address and that its device drops the old ones, and `tests/ha/sim_sounds.py` checks the sound library and its websocket commands. `sim_train.py` also sends a sound to a simulated hub that answers like the real one, loses a block, and checks the image it receives.
