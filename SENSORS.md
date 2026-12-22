# Sensors

Every sensor this component offers, what it means, and how to tune how often
it is published. The registers behind them, and the evidence for each, are in
[`REGISTERS.md`](REGISTERS.md).

Contents:

- [Which sensors are on](#which-sensors-are-on)
- [How often values are published](#how-often-values-are-published)
- [When the data stops](#when-the-data-stops)
- [Status](#status), [COP and efficiency](#cop-and-efficiency)
- Tables: [temperatures](#temperatures), [refrigerant circuit](#refrigerant-circuit),
  [compressor and fan](#compressor-and-fan), [water side](#water-side),
  [electrical](#electrical), [demand and state](#demand-and-state),
  [defrost](#defrost), [faults and settings](#faults-and-settings),
  [connection](#connection), [identity](#identity)
- [Differences between units](#differences-between-units)
- [How a message is decoded](#how-a-message-is-decoded)
- [Reading the debug log](#reading-the-debug-log)

## Which sensors are on

[`arotherm-modbus.yaml`](arotherm-modbus.yaml) has 84 entities in three groups:

| group | how many | where Home Assistant shows them |
|---|---|---|
| Main | 16 | on the device page and on automatic dashboards |
| Details | 33 | under *Diagnostic* on the device page |
| Optional | 35 | nowhere: they are switched off in the file |

The [dashboard card](https://github.com/thoutenbos/arotherm-modbus-card) uses
the first two groups. To switch on an optional sensor, remove the `# ` from its
lines and install the firmware again. To move one between groups, add or remove
`entity_category: diagnostic`.

`BETA` in a name means that what the register holds is likely, not certain.

## How often values are published

The bus repeats every register about once every 1.2 seconds. A numeric
sensor is published when its register changes, and an unchanged value is
republished once a minute, so Home Assistant sees changes within a poll
without receiving the same states over and over. Text and on/off sensors are
published only when they change. Set the interval with `heartbeat`:

```yaml
arotherm_modbus:
  heartbeat: 60s   # default; at most 30min. 0s publishes every poll
```

Some registers move by one step on almost every poll even when nothing is
happening: Delta T, Building Circuit Flow, and the 1/16 K steps of the
temperatures. Change detection can't catch these. Smooth or rate-limit
them with ESPHome's own sensor filters, per sensor:

```yaml
  delta_t:
    name: "Delta T"
    filters:
      - throttle_average: 30s   # one averaged value every 30 s
  building_circuit_flow:
    name: "Building Circuit Flow"
    filters:
      - delta: 10               # only when it moves by 10 L/h or more
```

The timers (`Time Since Defrost`, `Compressor Speed Stable Time`, `Fan Target
Stable Time`) count seconds, so the example limits them to one value in 30 s
with `throttle_with_priority: 30s`. Don't use a plain `throttle` for this: it can
swallow the one update that says a value has become unknown.

## When the data stops

A sensor becomes unknown once its register has not been seen for `timeout`,
and so does every calculated sensor that depends on it. It has a value again on
the first message after that.

```yaml
arotherm_modbus:
  timeout: 30s     # default; 10s to 30min. 0s keeps the last value for good
  bus_connected:
    name: "Bus Connected"
```

This works per register, because the blocks do not all fail together. With
the outdoor unit off, the indoor unit goes on writing its own (`0x1000`,
`0x1100`, `0x1200`), so `Outside Temp` stays while `Flow Temp` goes.
`Bus Connected` is on while the outdoor unit answers. That takes both units
and the bus between them, so it goes off whichever of the three fails.

In 6 million captured messages no block was away for more than 13 s, apart
from outages made on purpose. The serial number and firmware version keep
their last value.

After a restart every sensor is unknown until its first message arrives,
which takes about two seconds.

## Status

| `Status` | meaning |
|---|---|
| `Heating`, `Hot water` | the compressor runs, for the house or for the tank |
| `Defrosting` | melting ice off the outdoor unit, with heat from the heating water. Usually 7 to 10 minutes |
| `Starting` | pump and fan run for a minute before the compressor starts |
| `Stopping` | the compressor is off, the fan runs on for 1 to 10 minutes |
| `Waiting` | heat is wanted, but the compressor has to stay off for 3 minutes after a stop |
| `Off` | nothing to do |
| `Fault` | `Fault Code` holds a code |
| `Test` | a test program from the installer menu is running |
| `Running` | the compressor runs in a mode not seen yet, such as cooling |
| `No data` | the sniffer hears nothing |

A template sensor in the example file, made from registers that every unit seen
so far has. Checked by replaying eleven captures from two machines, one of them
a Split plus. `Running` and `No data` do not occur in those.

Home Assistant's own history card draws it as a coloured strip per day,
with nothing extra to install:

```yaml
type: history-graph
title: Heat pump
hours_to_show: 24
entities:
  - entity: sensor.arotherm_modbus_status
```

## COP and efficiency

Two more template sensors in the example file.

**`Heat Pump COP`** is `Heat Output` divided by `Electric Power Consumption`. It
is unknown, not `0`, whenever it would mean nothing:

- while the compressor is stopped, or drawing less than 50 W;
- for the first two minutes of each run. `Heat Output` is worked out from the
  water temperatures, so it lags while the water warms;
- while `Defrost Sequence` is on. The unit then takes heat *out* of the house,
  but `Heat Output` stays positive. An average of this sensor therefore leaves
  out what defrosts cost.

In space heating it reads roughly 5-15% **low**, most at low compressor speeds,
and less than that on hot water. Two errors work against each other:

- `Heat Output` is computed from the calibrated flow and return temperatures, so
  it is short by the calibration divided by their difference: 18-19% at a 1.8 K
  difference with a calibration of -0.3125 K.
- `Electric Power Consumption` reads about 5-7% low.

So use it to compare one cycle or day with another, not against a
manufacturer's figure or an energy bill. For a heat figure without the
calibration use `Building Circuit Flow x Delta T x 4.186 / 3600` (kW, pure
water).

**`Carnot Efficiency`** (optional) is that COP as a share of the Carnot COP
between the mean of flow and return and the air inlet temperature. That takes
the weather and the flow temperature out of the figure and leaves the machine
itself; real air-source units sit around 30-50%.

## The sensors

The register column says *(write)* for what the indoor unit sends to the outdoor
unit; everything else is read from the outdoor unit. *D2C* is `raw / 16`.

### Temperatures

| HA sensor | register | notes |
|---|---|---|
| `Air Inlet Temp` | `0x200B` | °C, D2C. The air the evaporator actually sees |
| `Outside Temp` | `0x1009` (write) | °C, D2C. The controller's damped outside temperature. The controller's first write after it boots carries "no value", which publishes nothing |
| `Flow Temp` | `0x200C` | °C, D2C. After the machine's flow/return calibration - see `Delta T` |
| `Return Temp` | `0x200D` | °C, D2C. After the flow/return calibration |
| `Delta T` | `0x2209`:`0x220A` (float) | K - the machine's own flow-minus-return *before* its calibration: `delta_t - (flow_temp - return_temp) = -flow_return_calibration`. Within 0.012 K of an MID-certified heat meter, where the calibrated pair reads up to 14% low at small differentials. Continuous rather than in 1/16 K steps |
| `Requested Flow Temp` | `0x1019` (write) | °C, D2C. A fixed hot-water setpoint under hot water; the weather-compensated, modulated setpoint under space heating; while idle a weather-dependent value that is *not* the heating curve. Not on the aroTHERM Split plus |
| `Flow-Return Calibration` | `0x1109` (write) | K, D2C (signed `raw / 16`) - Vaillant's D.003 (`CalibrationVLRL` in `ebusd`, which prints the raw count). The machine sets it itself and it can change: it has been seen to step `0` -> `-1` -> `-4` -> `-5` (-0.3125 K) -> `-3` within weeks. The controller re-measures it while the pump circulates with no heat input, for example in the air-venting test program |

### Refrigerant circuit

| HA sensor | register | notes |
|---|---|---|
| `Compressor Inlet Temp` | `0x2007` | °C, D2C |
| `Compressor Outlet Temp` | `0x2008` | °C, D2C. The highest seen is 81.9 °C, on a hot-water charge |
| `EEV Outlet Temp` | `0x2009` | °C, D2C |
| `Condenser Outlet Temp` | `0x200A` | °C, D2C |
| `Condenser Inlet Temp` | `0x1006` (write) | °C, D2C. The refrigerant at the gas side of the plate heat exchanger, on units with an indoor unit (confirmed on an aroTHERM Split plus). A monoblock sends "no value" here, so on a VWZ AI + aroTHERM 75/8.1 this entity stays unknown |
| `Condensing Temp` | `0x2126` | °C, D2C. `condensing - condenser_outlet` gives `Subcooling` to within one count in 98% of running polls |
| `Evaporating Temp` | `0x2128` | °C, D2C. `compressor_inlet - evaporating` approximates `Superheat` (an aroTHERM Split plus computes its superheat from `EEV Outlet Temp` instead); drives the frost model |
| `BETA Evaporating Temp Lower Limit` | `0x2157` | °C, D2C. Most likely the lowest evaporating temperature allowed: -30 while the fan is wanted, -18 while the circuit is reversed (-16 on a Split plus). `0` means no limit is set. `BETA` because the evaporating temperature once went 1.4 K past the -18 and nothing happened |
| `High Pressure` | `0x200F` | bar, `/10` |
| `Low Pressure` | `0x200E` | bar, `/10` |
| `Subcooling` | `0x212A` | K, D2C. The variable the expansion valve controls on this machine |
| `Subcooling Target` | `0x2129` | K, D2C. What the expansion valve works towards. On a Split plus a plain setpoint: 4.0 K heating, 5.0 K at a hot-water start. On a 75/8.1 it moves, and never goes below 4.0 K |
| `Superheat` | `0x212C` | K, D2C. Sits just above 0 K by design (its setpoint is 0), so near zero is not a fault |
| `EEV Position` | `0x2120` | steps, raw (absolute valve opening; 250 at rest, 525 is the end stop) |
| `EEV Min Position` | `0x2142` | steps, raw - the valve's lower limit. A constant 55 on a 75/8.1; on a Split plus 70 while running, about 225 after a defrost and 0 while the circuit is reversed |
| `EEV Position Status` | `0x212D` | %, `/10` |
| `Derated Temp Ceiling` | `0x2137` | °C, D2C. 80.00 °C, lowered along two straight segments once the evaporating temperature is below -5 °C (78 °C at -20 °C, 70 °C at about -24 °C). Which temperature it caps is not established |

### Compressor and fan

| HA sensor | register | notes |
|---|---|---|
| `Compressor Speed` | `0x2010` | rps, `/10` - measured |
| `Compressor Speed Target` | `0x2122` | rps, `/10` - the target the drive is working to: the controller's `Compressor Speed Command` while modulating, the outdoor unit's own schedule at a start, a stop and in a defrost. Leads the measured speed |
| `Compressor Speed Command` | `0x1002` (write) | rps, `/10` - the controller's speed command. The speed control loop lives in the controller: while it modulates, `Compressor Speed Target` takes this value on its next read. `0` in the pre-run and through a defrost |
| `Compressor Speed Min` | `0x2003` | rps, `/10` - the lower bound of the permitted speed, the modulation floor: 30 rps at or below about 5 °C air inlet, 20 rps in mild weather. `0` (window closed) when idle, in the pre-run and during a defrost |
| `Compressor Speed Max` | `0x2002` | rps, `/10` - the upper bound: 120 rps in the cold, falling in milder air. Fixed at 50-60 rps for 180 s after every start and 30-50 rps around a heating/hot-water changeover |
| `Compressor Slew Limit` | `0x213F`:`0x2140` (float) | rps/s - how fast the speed target may move: 2.0 when idle, for 180 s after a start, around a changeover and through a defrost; 0.2 in free modulation |
| `Compressor Speed Stable Time` | `0x2145` | s, unsigned - seconds since the compressor speed last moved more than 3% (cumulative band). The frost model waits on it |
| `Compressor Ramp State` | `0x214E` | **text**: `Off`, `Starting`, `At speed`, `Ramping up`, `Ramping down`, `Ramping down to stop` (any other bit pattern is spelled out bit by bit). Published on change only |
| `Fan1 Speed` | `0x2011` | rpm, raw - measured |
| `Fan Speed Target` | `0x2123` | rpm, raw - commanded; leads the measured speed by 1-2 polls |
| `Fan Target Stable Time` | `0x2146` | s, unsigned - seconds since the fan speed target last moved more than 3%. Runs whenever the fan target is set |

### Water side

| HA sensor | register | notes |
|---|---|---|
| `Water Pressure` | `0x2013` | bar, `/10` |
| `Building Circuit Flow` | `0x2014` | L/h, raw. The flow sensor; within 2% of an MID-certified heat meter in every mode. Always `0` on the Split plus |
| `Building Circuit Flow Split` | `0x100A` (write) | L/h, raw. An exact echo of `0x2014` on the VWZ AI; the only flow reading on the aroTHERM Split plus |
| `Pump Flow Estimate` | `0x2020` | L/h, raw. What the pump makes of the flow from its own operation. Within -4.9% to +1.6% of a certified heat meter, against 2% for `Building Circuit Flow`, so use that one as the flow. Drops to `0` at once when the pump stops. Not on a Split plus |
| `Building Circuit Flow Target` | `0x2001` | L/h, raw - the flow the outdoor unit asks for: 1205 L/h whenever a demand is active, `0` otherwise. With the pump at 100% a restrictive circuit can fall short of it |
| `Building Pump Power` | `0x1003` (write) | %, `/10` - the pump command |
| `Heat Output` | `0x1014` (write) | W, unsigned - the heat output the controller computes from flow and the *calibrated* flow/return pair, and the input to the outdoor unit's defrost decision. Inherits the calibration offset, so it reads low at small differentials (18-19% at 1.8 K with a -0.3125 K offset). Non-zero only while the compressor runs |
| `Hot Water Mode Active` | `0x1012` (write) | on while the outdoor unit is in hot-water mode; its edges are the moment the diverter valve moves |

### Electrical

| HA sensor | register | notes |
|---|---|---|
| `Electric Power Consumption` | `0x211B` | W, raw. Reads low against a separate electricity meter by a near-constant ratio - about 4.7% at normal load, about 7% when heavily throttled. 6-8 W in standby. Does not include the circulation pump |
| `Mains Voltage` | `0x201B` | V, `/50` (1 V resolution). Within 0.2 V of a separate mains voltage sensor. `0` while the drive sleeps, from 480 s after a stop until the next start |
| `Mains Current` (`active_current`) | `0x201C` | A, `/1000` - power over voltage, rounded up to the next 0.1 A. `0` while the drive sleeps |
| `Compressor Power` | `0x2018` | W, raw - the drive's own mains power. Unlike `Electric Power Consumption` it excludes the fan and standby load: 5-6 W at rest, rising with the cube of fan speed (about 20 W at 440 rpm, about 40 W at 620 rpm) and, in a defrost, the tray heater. `0` while the drive sleeps |
| `Compressor Motor Voltage` | `0x201E` | V, `/50` - the inverter's output: 2.3 V per rps up to about 95 rps, then flat at 217-218 V. Every reading carries about ±4 V of noise |
| `Compressor Motor Current` | `0x201F` | A, `/1000`. Agrees with `Compressor Power` over the whole speed range, but has not been checked with a clamp meter |
| `Drive Power Stage Temp` | `0x214F` | °C, D2C - the hot part of the inverter: air inlet plus 4-5 K at part load, 16 K on hot water. `0` is not a reading: the drive is asleep, or the part is at or below freezing |
| `Drive Ambient Temp` | `0x2153` | °C, D2C - air inlet plus about 4 K at any load. `0` means the same as above |

### Demand and state

| HA sensor | register | notes |
|---|---|---|
| `Demand Mode` | `0x1000` (write) | the controller's command: `0` idle, `1` space heating, `2` hot water, `4` installer test program, `5` defrost (initiated by the outdoor unit and acknowledged by the controller), `6` re-initialise (for a few seconds after the controller regains an outdoor unit it had lost) |
| `Outdoor Mode` | `0x2000` | the mode the outdoor unit is actually in, in the same codes. Follows `Demand Mode` 1.2 s later from idle, 91.2 s later on a heating/hot-water changeover with the compressor running (the moment the diverter valve moves), and originates `5` for a defrost |
| `Demand State` | `0x2144` | the outdoor unit's demand and defrost state machine: `0` idle, `1` pre-run (60 s of pump and fan before the compressor), `3` running, `4` fan run-on after a stop (64 s, or 604 s at an air inlet of about 6 °C or below), and `5` `6` `7` `8` `9` `11` for the stages of a defrost, with `12` for a moment at its end. Both demand edges land within a second of the `Demand Mode` write |
| `Run Phase` | `0x2015` | `0` idle, `1` a heating or hot-water episode in progress, `6` post-episode lockout. Holds `1` across many demand cycles inside one long heating call, so it does **not** mean the compressor is running - use `Demand Mode`, `Demand State` or `Compressor Speed` for that |
| `Demand Window` | `0x215C` | `150` from the start hand-off until 482 s after the compressor stops, else `0` |
| `Lockout Duration` | `0x221D`:`0x221E` (float) | s - a stored `480.0`: how long the drive stays awake after the compressor stops, and how long `Run Phase` takes to unwind after an episode. It is not a restart lock - see `Hold-off Countdown` |
| `Hold-off Countdown` | `0x211C` | s - the outdoor unit's minimum off-time, enforced by the outdoor unit itself: 180 s from every compressor stop (a demand raised earlier is accepted in the poll it reaches 0), and 485 s from the moment a lost controller is heard again, after which `Fault Code` clears |
| `Episode Active` | `0x1004` (write) | on while the controller runs a heating or hot-water episode; `Run Phase` follows it 1-6 polls later |
| `Lockout Flag` | `0x2121` | off from the start hand-off until 480 s after the compressor stops, on otherwise |
| `Re-initialise Flag` | `0x1018` (write) | on together with `Demand Mode` 6 |

### Defrost

| HA sensor | register | notes |
|---|---|---|
| `Defrost Sequence` | `0x2006` | on for the **whole** defrost, from preparation to recovery (`Demand State` `5` to `11`): the window in which heat is taken out of the house, and the one to drive an automation off |
| `Defrost Active` | `0x2131` | on only while the refrigerant circuit is reversed (`Demand State` `6` to `8`) |
| `Tray Heater Active` | `0x212F` | the condensate tray heater, about 85 W on a 75/8.1 and 178 W on a Split plus. On in a defrost once the air inlet is at or below 0 °C, off 300 s after the sequence ends |
| `Defrost Capacity Loss` | `0x2160`:`0x2161` (float) | % - `100 x (1 - Heat Output / Defrost Reference Heat Output)`. **A defrost is commanded once this has been at or above its threshold, the next row, for 60 s.** Negative values are real (output above the reference); frozen for 300 s after a compressor speed change; `0` while the coil is above freezing |
| `Defrost Capacity Loss Threshold` | `0x2149` | %, `/10` - 15% at an evaporating temperature between -5 and -15 °C, rising to 18% at 0 °C and falling to 10% at -25 °C. `0` while the coil is above freezing |
| `Defrost Temp Difference Threshold` | `0x2156` | K, D2C - the second trigger: **a defrost is also commanded once `Air Inlet Temp` minus `Evaporating Temp` has been at or above this for 300 s.** It follows the air temperature and the compressor speed. `0` while the coil is above freezing |
| `BETA Defrost Trigger` | `0x2158` | which of the two it was: `1` capacity loss, `4` temperature difference. Visible for one poll at most, and only 4 of 27 defrosts showed it, so a defrost without a value here says nothing |
| `Defrost Reference Heat Output` | `0x2147` | W, unsigned - the clean-coil reference: the mean `Heat Output` over 180 s of steady compressor speed, taken once the frost model is live, then rescaled with compressor speed |
| `Defrost Reference Attempt` | `0x2148` | how often taking that reference has failed: up by one each time the compressor speed drifts more than 3% before it is taken. Values up to 4 have been seen. Also `0` until 600 s after the previous defrost |
| `Frost Model Capacity Term` | `0x214B` | unsigned - above `0` while the unit keeps track of frost: the evaporating temperature has been below -0.50 °C for 600 s with the compressor running. The value itself is most likely the heat output it expects of a clean coil, in an unknown unit |
| `Time Since Defrost` | `0x214C` | s, unsigned - since the last defrost ended. A reset to `0` marks a defrost. It does not wrap: 18.2 h after a defrost it reaches 65,535 and drops to `0`, so `0` also means "none in the last 18 hours" |

A forced defrost from the installer test program (P.12) runs the same
sequence. The sequence and the frost model behind it are described in
[`REGISTERS.md`](REGISTERS.md) sections 5.6 and 5.7.

### Faults and settings

| HA sensor | register | notes |
|---|---|---|
| `Fault Code` | `0x2100` | the fault code shown on the Vaillant display, `65535` (`0xFFFF`) when there is none. Only one code has been seen so far: `9998`, F.9998 loss of communication, which the outdoor unit raises when a lost controller comes back and clears 485 s later. Other codes are expected to read the same way, but none has been seen to confirm it |
| `BETA Status Code` | `0x210A` | unsigned - an abnormal status code, `314` for S.314, return temperature too high. `65535` when there is none. Not the running status (S.100, S.104) that `ebusd` reports. Seen once, on a Split plus |
| `Silent Mode Active` | `0x110D` (write) | on while the controller's noise-reduction program runs; the outdoor unit drops `Compressor Speed Max` to 84 rps for as long as it is set |
| `Silent Mode Reduction` | `0x1101` (write) | %, `/10` - the silent mode setting: how far the compressor speed is cut while it runs |
| `Test Program` | `0x2005` | the step of an installer test program, `0` outside one: `4` air venting (P.06), `6` forced defrost (P.12) |
| `BETA Test Step Complete` | `0x2004` | on for two polls at the end of the forced-defrost test. Seen once |

An external power limit (EEBus) is not on this bus: the controller enforces
it with `Demand Mode` and `Compressor Speed Command`, and cannot hold it
during the 180 s start window, where the outdoor unit fixes the speed.

### Connection

| HA sensor | register | notes |
|---|---|---|
| `Bus Connected` | - | on while the outdoor unit answers. See [When the data stops](#when-the-data-stops) |

### Identity

| HA sensor | register | notes |
|---|---|---|
| `Serial Number` | `0x1203`-`0x1214` (write) | **text** - the unit's 28-character serial number |
| `Firmware Version` | `0x2203`-`0x2205` | **text** - `major.minor.patch` |

## Differences between units

The register *layout* is the same on every unit seen so far; what differs is
how many registers each block carries, and on the split unit which side
owns the water circuit:

| block | VWZ AI + aroTHERM 75/8.1 | VWZ AI + aroTHERM plus 7 kW | aroTHERM Split plus (VWL 75/8.2 + VWL 77/8.2 IS) |
|---|---|---|---|
| write `0x1000` | 26 | 26 | 25 |
| write `0x1100` | 15 | 15 | 14 |
| write `0x1200` | 25 | 25 | 24 |
| read `0x2000` | 34 | 35 | 32 |
| read `0x2100` | 98 | 98 | 98 |
| read `0x2200` | 73 | 73 | 73 |

Read responses are attributed to their request, and every sensor is matched
against the block that actually arrived, so a register past the end of a
short block publishes nothing and its entity stays unknown. Nothing needs
configuring and nothing errors.

On an **aroTHERM Split plus** the indoor unit owns the water circuit.
`Building Circuit Flow Split` is the flow there. You can remove
`water_pressure` and `requested_flow_temp`, which stay unknown, and
`building_circuit_flow`, which stays 0. Of the optional sensors `run_phase`
stays 0 and `pump_flow_estimate` unknown.

The register map was built on the VWZ AI + aroTHERM 75/8.1. The Split plus
has been checked against a capture from
[#4](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/4), which
is in the test data. It differs in places: `Condenser Inlet Temp` only reads
there, its superheat is worked out from `EEV Outlet Temp`, and its compressor
does not go below 30 rps where the 75/8.1 goes to 20 (see
[`REGISTERS.md`](REGISTERS.md)). On the 7 kW unit of
[#2](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/2) only the
basic readings and the `Delta T` identity have been checked. Other units are
unverified; reports either way are welcome.

## How a message is decoded

The firmware validates every reassembled message against the standard
Modbus RTU CRC-16 and decodes it by function code. A write request names its
own start register; a read response does not, so it is attributed to the
read request seen just before it (start register and count). Only when no
matching request was seen - right after boot, or if the request was lost -
does it fall back to the known block lengths (34 or 32 -> `0x2000`, 98 ->
`0x2100`, 73 -> `0x2200`), and a response that matches neither is dropped.

Each register is a big-endian 16-bit word, read as a signed integer unless
the table says *unsigned* (timers and powers that run past 32,767) and then
scaled: D2C `raw / 16` for temperatures, `/10`, `/50` (volts), `/1000`
(amps). Four values are 32-bit IEEE-754 floats (big-endian, high word
first) spanning a register and the one after it, and are only published
when both halves are in the block and the value is finite. Three registers
are published as text, and those that only ever hold 0 or 1 as on/off sensors;
any other word there makes the sensor unknown, not on.

Temperatures use eBUS's D2C convention (`°C = raw / 16`, signed 16-bit), even
though the framing around it is genuine Modbus.

Codes such as `Demand Mode` and `Fault Code` have no state class, so Home
Assistant keeps their history but no long-term statistics: the average of a
code means nothing.

### "No sensor fitted"

A register whose probe is not fitted sends a marker rather than a reading,
and publishing it scaled would put a plausible-looking wrong number in Home
Assistant: `0x8000` on a temperature is -2048 °C, and `0xFFFF` on the water
pressure is -0.1 bar. The entity is unknown for as long as that is sent, also
when a probe fails after having worked.
`0x8000` is treated this way on every temperature register; `Water Pressure`
also treats `0xFFFF` this way. `Fault Code` does publish `0xFFFF`, because
there it means "no fault".

### What is not decoded yet

271 registers exist across six blocks on the VWZ AI, and 80 sensors are
published from them. The rest are echoes of a published register, constants and
placeholders, static identity or configuration, or a meaning that is not
certain enough yet. [`REGISTERS.md`](REGISTERS.md) has them all, with a list of
open questions. If you have a similar unit and want to help, see
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Reading the debug log

At `level: DEBUG` every valid message is logged with its hex dump, about
2 kB/s, whatever is decoded as a sensor. At `VERBOSE` every register in it is
spelled out as well, `regs=[2000=0001(0.06) ...]` with each value also at the
D2C `/16` scale, which makes it about 6 kB/s. The sensors need neither, and at
`INFO` the text is not even built.

Bytes that cannot be framed as a message - line noise, or the ten-byte
announcement a unit sends once when it powers up
(`55 AA 00 FF 01 03 07 80 C0 E0`) - are logged as `UNFRAMED` lines instead of
being dropped silently.

**A debug log contains your serial numbers.** The `0x1200` write block and the
`0x2200` read block carry those of the indoor and outdoor units as text. Scrub
them before you post a log:
[`tests/tools/import_capture.py`](tests/tools/import_capture.py) does that for
you. The optional `Serial Number` sensor publishes one to Home Assistant, so
leave it off if you would rather not have it there.

`time_id` is optional. It only puts the time in the log lines, which read `[??]`
without it.
