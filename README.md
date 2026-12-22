# aroTHERM Modbus for Home Assistant

**See what your Vaillant aroTHERM heat pump is really doing.** A small ESP32
board listens in on the cable between the outdoor and the indoor unit, and puts
the unit's own readings in Home Assistant: temperatures, pressures, compressor
speed, heat output, COP, and how close the next defrost is.

No cloud and no account. And it only listens: the firmware has no code to send
anything to your heat pump.

[![tests](https://github.com/thoutenbos/esphome-arotherm-modbus/actions/workflows/tests.yml/badge.svg)](https://github.com/thoutenbos/esphome-arotherm-modbus/actions/workflows/tests.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)

[![The aroTHERM Modbus card: a time bar of the last 24 hours, power, heat, COP and flow, the status with its reason, and the refrigerant circuit with every reading in place](images/dashboard-card.png)](https://github.com/thoutenbos/arotherm-modbus-card)

*The [aroTHERM Modbus card](https://github.com/thoutenbos/arotherm-modbus-card)
for Home Assistant, shown here with made-up readings.*

## What you get

- **A plain answer to "what is it doing?"** `Heating`, `Hot water`,
  `Defrosting`, `Waiting`: one word, ready for a dashboard or an automation.
- **Live readings.** The unit repeats everything every 1.2 seconds, so you see a
  start, a stop or a defrost as it happens.
- **The defrost, explained.** The outdoor unit publishes how much heat it is
  losing to frost and the limits that start a defrost, so you see it build up.
- **As much detail as you want.** 16 main sensors and 33 for diagnosis are on
  from the start. Another 35 are one edit away.
- **An open book.** All 271 registers on this cable are
  [documented](REGISTERS.md), including the ones nobody understands yet.

## Does it work with my heat pump?

It is made for the newer aroTHERM units, whose outdoor and indoor unit talk
**Modbus** to each other.

| Heat pump | How well it works |
|---|---|
| aroTHERM plus VWL 75/8.1 with VWZ AI | The unit all of this was worked out on |
| aroTHERM plus 7 kW with VWZ AI, other firmware ([#2](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/2)) | Works; the basic readings were checked |
| aroTHERM plus VWL 105/8.1 ([#6](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/6)) | Readings look right to its owner. Only one of its two fans shows |
| aroTHERM plus VWL 125/8.1 with VWZ AI ([#5](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/5)) | Works, says its owner |
| aroTHERM Split plus VWL 75/8.2 with VWL 77/8.2 IS ([#4](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/4)) | Works; checked against a recording. It has [a few readings less](SENSORS.md#differences-between-units) |

**Not sure about yours?** Look up the connection between the two units in the
installation manual. *Modbus* or *communication cable*, with terminals A and B,
is what you need. If it says *eBUS*, you want
[ebusd](https://github.com/john30/ebusd) instead.

Is yours not in the table? [Tell us how it went](https://github.com/thoutenbos/esphome-arotherm-modbus/issues).

## Get started

You need Home Assistant with the
[ESPHome Device Builder](https://esphome.io/guides/getting_started_hassio/), a
USB-C cable, a two-wire cable to your heat pump, and one board.

```mermaid
flowchart LR
    O[Outdoor unit] ---|A and B| I[Indoor unit]
    O -.- B[ESP32 board<br>listens only]
    B -->|Wi-Fi| H[Home Assistant]
```

### 1. Get the board

The easy choice is the
**[WeAct CAN485 board](https://aliexpress.com/item/1005010707384176.html)**: an
ESP32 with isolated RS-485 built in. There is nothing to solder, and the example
configuration already matches its pins.

*Have an ESP32 lying around? [Build your own](#build-your-own) instead.*

### 2. Set its switches

There are two small switches next to the terminal marked **RS485**. Set both to
**OFF**:

- `120Ω`
- `PUPD`

They are for a board at the end of a cable. Yours listens in halfway, and would
disturb the bus with them on.

### 3. Install the firmware

1. In ESPHome Device Builder, add a new device and replace everything in its
   configuration with [`arotherm-modbus.yaml`](arotherm-modbus.yaml).
2. Add these to your ESPHome secrets:

   ```yaml
   wifi_ssid: "your network"
   wifi_password: "your password"
   api_encryption_key: "..."   # make one at https://esphome.io/components/api/
   ota_password: "a password you make up"
   ```

3. Connect the board with the USB cable and choose *Install*. Take out any SD
   card first. Later updates go over Wi-Fi.

### 4. Connect it to the heat pump

> [!CAUTION]
> There is mains voltage behind the covers of both units. Switch off the power
> to both before you open one, and leave this step to an installer if you are
> not sure.

Two wires run between the outdoor and the indoor unit, on terminals **A** and
**B**. Leave them where they are and add yours to the same terminals:

| Board, terminal `RS485` | Heat pump |
|---|---|
| `A/+` | A |
| `B/-` | B |
| `G1` | leave empty |

You can do this at either end, and indoors is usually easier. On the outdoor
unit the connector is marked `X225`.

Then power the board over USB, or with 5-36 V on its `VIN` and `GND` terminals.

### 5. Add it to Home Assistant

Home Assistant finds the board by itself: *Settings*, *Devices & services*, then
*Add* next to **aroTHERM Modbus**. The first values are there within seconds.

**`Bus Connected` stays off?** Swap the two wires on the board. Manufacturers
don't agree on which one is A, and it does no harm to get it wrong.

### 6. Add the card

Install the [aroTHERM Modbus card](https://github.com/thoutenbos/arotherm-modbus-card)
for the dashboard in the picture. It finds the sensors by itself.

## Is it safe for my heat pump?

It can't send commands, for two independent reasons:

1. **The firmware can't write.** It sets up the serial port with a receive pin
   only, and contains no code that sends.
2. **The board's transmitter is off.** On the WeAct board a resistor keeps it
   switched off, and the firmware never touches the pins that could change that.
   If you build your own, you wire it off for good.

The WeAct board also isolates the bus from the ESP32 and its power supply.

You do open the unit yourself, at your own risk, and it may matter for your
warranty. This project is not connected to Vaillant.

## Build your own

Any ESP32 or ESP32-S3 works with an RS-485 module, such as a MAX3485 or SP3485.
An isolated module is the safer choice. Other ESP32 chips, such as the C3, lack
the serial port this needs. The S3 firmware builds, but nobody has tried it on a
heat pump yet.

| RS-485 module | connect to |
|---|---|
| A, B | the heat pump's A and B |
| RO | GPIO21 of the ESP32 |
| DE and RE | GND, both |
| DI | nothing |

With DE on GND the module can never send. If RO is on another pin, change
`rx_pin` in the configuration. Many modules carry a 120 Ω resistor between A and
B: remove it, or its jumper.

## Good to know

- **It needs ESPHome 2025.12 or newer**, and is built with 2026.12.2.
- **To stay on one version**, put a release such as `v0.11.0` at `ref:` in the
  configuration. With `main` you get the newest one each time you install.
- **Coming from v0.10?** Some entity IDs change. Read
  [Upgrading](CHANGELOG.md#upgrading-from-v0100) first.
- **COP is an estimate.** It is made from the unit's own figures and reads
  roughly 5-15% low while heating.
  [Why](SENSORS.md#cop-and-efficiency).

## More to read

| | |
|---|---|
| [SENSORS.md](SENSORS.md) | What every sensor means, how often it updates, and how to change that |
| [REGISTERS.md](REGISTERS.md) | The protocol: all 271 registers, what the unit does step by step, and what is still unknown |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each release |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to help, also without programming: a recording of your unit is worth a lot |
| [tests/](tests/README.md) | How the decoder is tested against real recordings |

## Thanks

To everyone who sent recordings and reports, and to
[ebusd](https://github.com/john30/ebusd), whose field definitions helped to name
many registers.

## License

[GPL-3.0](LICENSE)
