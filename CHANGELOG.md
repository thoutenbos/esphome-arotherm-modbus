# Changelog

All notable changes to this component. Sensors are listed by their
configuration key, with the name used in the example
[`arotherm-modbus.yaml`](arotherm-modbus.yaml) and the register they read;
[`REGISTERS.md`](REGISTERS.md) has the evidence for each.

## [v0.11.0] - 2026-12-22

Sixteen new sensors, values that expire when the data stops, on/off sensors
that say `on` and `off`, and a shorter example configuration. There is also a
[dashboard card](https://github.com/thoutenbos/arotherm-modbus-card) now.
**This release has breaking changes**, listed first.

This version has 80 sensors (68 numeric, 9 on/off, 3 text), and `Bus Connected`.

### Upgrading from v0.10.0

Your configuration needs a change if it uses one of these:

1. **`condensor_inlet_temp` and `condensor_outlet_temp`** are now
   `condenser_inlet_temp` and `condenser_outlet_temp`. ESPHome refuses the old
   keys.
2. **Lambdas that read an on/off sensor**, such as
   `id(defrost_active).state == 1`. The state is now `true` or `false`, so
   write `id(defrost_active).state`. Sensor filters such as `delta` no longer
   apply to these either.

Then check in Home Assistant:

3. **Entity IDs that change.** The old entities become unavailable and can be
   deleted; their history stays under the old name. Dashboards and automations
   need the new one.

   | was | is now |
   |---|---|
   | `sensor.…_condensor_outlet_temp` | `sensor.…_condenser_outlet_temp` |
   | `sensor.…_condensor_inlet_temp` | `sensor.…_condenser_inlet_temp` |
   | `sensor.…_defrost_active` | `binary_sensor.…_defrost_active` |
   | `sensor.…_defrost_sequence` | `binary_sensor.…_defrost_sequence` |
   | `sensor.…_hot_water_mode_active` | `binary_sensor.…_hot_water_mode_active` |
   | `sensor.…_silent_mode_active` | `binary_sensor.…_silent_mode_active` |
   | `sensor.…_episode_active` | `binary_sensor.…_episode_active` |
   | `sensor.…_lockout_flag` | `binary_sensor.…_lockout_flag` |
   | `sensor.…_re_initialise_flag` | `binary_sensor.…_re_initialise_flag` |

   Automations compare with `on` and `off` instead of `1` and `0`.
4. **Repair notices about statistics.** For the flow and expansion valve
   sensors, choose to update the unit without converting: the numbers are the
   same. The statistics of codes such as `Demand Mode` can be deleted.

**The new example has fewer sensors switched on.** If you replace your file
with it, switch on what you use. If you keep your own file, nothing disappears.
Compare it with the new one for `timeout`, `bus_connected`, `Status` and the
corrected `Heat Pump COP`.

### Breaking

- **`condensor` is spelled `condenser`**, in the two keys and their names.
- **Registers that only ever hold 0 or 1 are binary sensors**: the seven in the
  table above. Any other word there makes the sensor unknown.
- **Configurations that could never work are refused**: a second
  `arotherm_modbus` in one device, a chip without UART2 such as the ESP32-C3,
  and an `rx_pin` that the flash chip uses. ESP32-S3 pins above 39, refused
  before, are accepted.
- **The example needs ESPHome 2025.12 or newer.**

### Added

| key | name | register | what it is |
|---|---|---|---|
| `defrost_capacity_loss_threshold` | Defrost Capacity Loss Threshold | `0x2149` | % - the capacity loss that starts a defrost |
| `defrost_temp_difference_threshold` | Defrost Temp Difference Threshold | `0x2156` | K - the second trigger: air inlet minus evaporating temperature |
| `tray_heater_active` | Tray Heater Active | `0x212F` | on/off - the condensate tray heater |
| `subcooling_target` | Subcooling Target | `0x2129` | K - what the expansion valve works towards |

Switched off in the example configuration:

| key | name | register | what it is |
|---|---|---|---|
| `pump_flow_estimate` | Pump Flow Estimate | `0x2020` | L/h - the flow the pump works out from its own operation |
| `compressor_motor_voltage` | Compressor Motor Voltage | `0x201E` | V - the inverter's output |
| `compressor_motor_current` | Compressor Motor Current | `0x201F` | A |
| `drive_power_stage_temp` | Drive Power Stage Temp | `0x214F` | °C - the hot part of the inverter |
| `drive_ambient_temp` | Drive Ambient Temp | `0x2153` | °C |
| `eev_min_position` | EEV Min Position | `0x2142` | steps - the expansion valve's lower limit |
| `silent_mode_reduction` | Silent Mode Reduction | `0x1101` | % - the silent mode setting |
| `frost_model_capacity_term` | Frost Model Capacity Term | `0x214B` | above 0 while the unit keeps track of frost |
| `evaporating_temp_lower_limit` | BETA Evaporating Temp Lower Limit | `0x2157` | °C |
| `defrost_trigger` | BETA Defrost Trigger | `0x2158` | which of the two triggers started a defrost |
| `status_code` | BETA Status Code | `0x210A` | an abnormal status code such as S.314 |
| `test_step_complete` | BETA Test Step Complete | `0x2004` | on/off - the end of a forced defrost |

`BETA` in a name means that what the register holds is likely, not certain.

- **Values expire.** A sensor becomes unknown when its register has not been
  seen for `timeout` (new option, default `30s`, 10 s to 30 min; `0s` keeps the
  last value, as before). Until now a dead bus left every sensor on its last
  reading for good.
- **`bus_connected`**, an on/off sensor that is on while the outdoor unit
  answers.
- **`heartbeat`** (new option, default `60s`, at most `30min`): values are
  published when they change, and unchanged ones once per heartbeat. Before
  this, every register went to Home Assistant on every poll, about every 1.2
  seconds, whether it had moved or not. On a unit in standby that cuts traffic
  from about 3,000 states a minute to about 60. `heartbeat: 0s` restores the old
  behaviour. Automations on `on_value` now run on changes and heartbeats rather
  than on every poll.
- **`Status`** in the example configuration: one word for what the heat pump is
  doing, such as `Heating`, `Defrosting` or `Waiting`.
- Documentation: a new [`README.md`](README.md) with a step-by-step start, and
  [`SENSORS.md`](SENSORS.md) for what every sensor means.

### Changed

- **The example configuration** is in three groups: 16 main sensors, 33 shown
  under *Diagnostic*, and 35 switched off. On the reference unit that sent about
  45% fewer updates while heating than with all 84 on. The timers send at most
  one value in 30 s.
- **`Heat Pump COP`** in the example is unknown whenever it would mean nothing,
  instead of `0` or its last value: with the compressor stopped, for the first
  two minutes of a run, and during a defrost, when the reported heat is taken
  *from* the house. `Carnot Efficiency` follows it. Copy the lambdas into an
  existing configuration to pick this up.
- **Units and types**: flow in `L/h` and valve positions in `steps`; temperature
  differences and the pump command are no longer typed as a temperature and a
  power factor. Codes no longer have a state class, so Home Assistant stops
  averaging them.
- **The second `Building Circuit Flow`**, `building_circuit_flow_split`, is
  called `Building Circuit Flow Split` in the example.
- **Logging**: the decoded `regs=[...]` part of a message is only logged at
  `VERBOSE`, which takes a `DEBUG` log from 6.0 to 2.2 kB/s, and no text is built
  for a level that is off. A single `0x00` byte left over between messages is
  logged at `VERBOSE` instead of as a warning. The settings are shown when a log
  client connects.
- **`time_id` is optional.** It only puts the time in the log lines.
- About 15 kB less RAM.

### Fixed

- **Builds with ESP-IDF 6** (ESPHome 2026.12 and later), which failed with
  `soc/uart_periph.h: No such file or directory`
  ([#7](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/7)).
- A probe that fails while running makes its sensor unknown instead of leaving
  the last reading.
- Valid messages that arrive right behind a corrupt one are no longer lost.

### New in the register map

All registers that were still open were gone through again; see
[`REGISTERS.md`](REGISTERS.md).

- **A defrost has two triggers.** The capacity loss at or above its limit for
  60 s, or the air inlet minus the evaporating temperature at or above its limit
  for 300 s. The unit publishes both limits.
- **The capacity-loss limit is a curve**, not a fixed 15%: 18% at an evaporating
  temperature of 0 °C, 15% between -5 and -15 °C, 10% at -25 °C.
- **`Defrost Reference Attempt` counts failures**, not attempts: `0` means the
  reference was taken at the first try.
- **`Compressor Outlet Temp`** has reached 81.9 °C, so the earlier argument that
  it can't be the discharge gas temperature is withdrawn.

## [v0.10.0] - 2026-11-19

Eleven new sensors, "no sensor fitted" handling, and the outdoor unit's
side of power-up, loss of communication and the installer settings. No
breaking changes: every key of v0.9.1 is still there with the same meaning.
This version has 64 sensors (61 numeric, 3 text); four of them are commented
out in the example configuration.

### Added

| key | name | register | what it is |
|---|---|---|---|
| `compressor_speed_command` | Compressor Speed Command | `0x1002` | rps - the controller's speed command, which the outdoor unit's target follows while modulating |
| `condensor_inlet_temp` | Condensor Inlet Temp | `0x1006` | °C - refrigerant at the gas side of the plate heat exchanger, on units with an indoor unit (aroTHERM Split plus); unknown on a monoblock |
| `outdoor_mode` | Outdoor Mode | `0x2000` | the mode the outdoor unit is actually in, in the same codes as Demand Mode |
| `compressor_power` | Compressor Power | `0x2018` | W - the drive's own mains power, without the fan and standby load |
| `holdoff_countdown` | Hold-off Countdown | `0x211C` | s - the outdoor unit's minimum off-time after a compressor stop (180 s), and the 485 s after a lost controller returns |
| `fault_code` | Fault Code | `0x2100` | the fault code on the Vaillant display (`9998` = F.9998), `65535` when there is none. Only one code has been seen so far |
| `silent_mode_active` | Silent Mode Active | `0x110D` | `1` while the controller's noise-reduction program runs |

Commented out in the example configuration, for diagnostics:

| key | name | register | what it is |
|---|---|---|---|
| `episode_active` | Episode Active | `0x1004` | the controller's heating/hot-water episode flag, which `Run Phase` follows |
| `lockout_flag` | Lockout Flag | `0x2121` | clear from the start hand-off until 480 s after the compressor stops |
| `reinitialise_flag` | Re-initialise Flag | `0x1018` | set together with `Demand Mode` 6 |
| `test_program` | Test Program | `0x2005` | the step of an installer test program |

Component:

- **"No sensor fitted" publishes nothing.** `0x8000` on any temperature
  register and `0xFFFF` on `water_pressure` used to be published scaled
  (-2048 °C, -0.1 bar); the entity now stays unknown instead. This mostly
  affects the aroTHERM Split plus, whose water pressure register is not
  fitted, and every unit's outside temperature in the first poll after the
  controller boots.
- A 32-register response with no request before it - right after boot on an
  aroTHERM Split plus - is now placed in `0x2000` instead of being dropped.
- Bytes that cannot be framed as a message are logged at `DEBUG` as
  `UNFRAMED` lines instead of being dropped silently. That includes the
  ten-byte announcement a unit sends once when it powers up.

Tests: ten aroTHERM Split plus datasets from
[#4](https://github.com/thoutenbos/esphome-arotherm-modbus/issues/4), and
unit cases for the behaviour above.

### Changed

- **`demand_mode`** has two more values: `4` while an installer test
  program runs (with the step in `test_program`), and `6` for a few seconds
  after the controller regains an outdoor unit it had lost.
- **`compressor_speed_target`** is documented as what it is: the
  controller's command while modulating, the outdoor unit's own schedule at
  a start, a stop and in a defrost.
- **`REGISTERS.md`**:
  - New sections on who decides what (the speed control loop lives in the
    controller; the outdoor unit sets the envelope and owns start, stop and
    defrost), power-up and loss of communication, and the installer settings
    and test programs (an EEBus power limit is not on the bus; silent mode
    is one flag; the forced-defrost test runs the normal defrost sequence).
  - The 180 s countdown is the outdoor unit's enforced minimum off-time, and
    the 480 s lockout is only how long the drive stays awake - not a restart
    lock.
  - The refrigerant identities are close but not exact: `condensing -
    condensor outlet` matches `subcooling` within one count in 98% of running
    polls, `compressor inlet - evaporating` matches `superheat` more loosely.
    An aroTHERM Split plus computes its superheat from the expansion valve
    outlet temperature instead.
  - Cross-checked against the aroTHERM Split plus capture: `0x2139` is the
    stored modulation floor that `Compressor Speed Min` never goes below (300
    on the Split plus, 200 here), and `0x2142` is most likely the expansion
    valve's lower limit.
  - The defrost reference re-latch can take longer than 300 s when the
    compressor speed is not yet steady.
- **Example configuration:** the new sensors, a "Faults and settings"
  group, and the four diagnostic sensors as comments.

## [v0.9.1] - 2026-11-11

First release candidate, and the first tagged version. Changes are listed
against the previous state of `main`, which had 36 sensors; this version has
53 (50 numeric, 3 text).

### Breaking changes

Configurations that use these keys fail validation and need updating:

- **`load_step` (`0x201C`) is replaced by `active_current`** (`Mains
  Current`). The register turned out to be the unit's mains current, not a
  percentage: it is now published in A (`raw / 1000`, 0.1 A resolution)
  instead of `%` (`raw / 100`).
- **`compressor_run_time` (`0x2146`) is replaced by `fan_target_stable_time`**
  (`Fan Target Stable Time`). The register is not the compressor's run time:
  it counts the seconds since the fan speed *target* last moved more than 3%,
  and runs whenever the fan target is set, including before the compressor
  starts and after it stops.
- **`flow_rate_secondary` (`0x2020`) is removed.** What this second
  flow-like figure measures is still not established, so it is no longer
  published.

### Added

Sensors:

| key | name | register | what it is |
|---|---|---|---|
| `heat_output` | Heat Output | `0x1014` | W - the heat output the controller computes and the outdoor unit's defrost logic uses |
| `hot_water_mode_active` | Hot Water Mode Active | `0x1012` | `1` while the outdoor unit is in hot-water mode; the edges mark the diverter valve moving |
| `building_circuit_flow_target` | Building Circuit Flow Target | `0x2001` | l/h - the flow the outdoor unit asks for (1205 l/h during a demand) |
| `compressor_speed_min` | Compressor Speed Min | `0x2003` | rps - lower bound of the permitted compressor speed, the modulation floor |
| `compressor_speed_max` | Compressor Speed Max | `0x2002` | rps - upper bound of the permitted compressor speed |
| `compressor_slew_limit` | Compressor Slew Limit | `0x213F`:`0x2140` | rps/s - how fast the speed target may move (2.0 or 0.2) |
| `compressor_speed_stable_time` | Compressor Speed Stable Time | `0x2145` | s - since the compressor speed last moved more than 3% |
| `fan_target_stable_time` | Fan Target Stable Time | `0x2146` | s - since the fan speed target last moved more than 3% (replaces `compressor_run_time`, see above) |
| `mains_voltage` | Mains Voltage | `0x201B` | V |
| `active_current` | Mains Current | `0x201C` | A (replaces `load_step`, see above) |
| `demand_window` | Demand Window | `0x215C` | `150` from the compressor start hand-off until 482 s after it stops |
| `defrost_sequence` | Defrost Sequence | `0x2006` | `1` for the whole defrost, from preparation to recovery |
| `defrost_active` | Defrost Active | `0x2131` | `1` while the refrigerant circuit is reversed |
| `defrost_capacity_loss` | Defrost Capacity Loss | `0x2160`:`0x2161` | % below the clean-coil reference; a defrost is commanded after 60 s at or above 15 |
| `defrost_reference_heat_output` | Defrost Reference Heat Output | `0x2147` | W - the clean-coil reference |
| `defrost_reference_attempt` | Defrost Reference Attempt | `0x2148` | which attempt at taking that reference this is |
| `time_since_defrost` | Time Since Defrost | `0x214C` | s - since the last defrost ended |

Text sensors (new: the component can now publish text):

| key | name | register | what it is |
|---|---|---|---|
| `serial_number` | Serial Number | `0x1203`-`0x1214` | the unit's 28-character serial number |
| `firmware_version` | Firmware Version | `0x2203`-`0x2205` | `major.minor.patch` |
| `compressor_ramp_state` | Compressor Ramp State | `0x214E` | `Off`, `Starting`, `At speed`, `Ramping up`, `Ramping down`, `Ramping down to stop`; published on change only |

Component:

- Text sensors, and the `/50` and `/1000` scales.
- Timers and powers are read as **unsigned** 16-bit values, so they no
  longer go negative past 32,767.

### Changed

- **`demand_mode`** (`0x1000`) has a fifth value, `5`, for defrost.
- **`demand_state`** (`0x2144`) is a ten-state machine: besides `0` idle,
  `1` pre-run, `3` running and `4` fan run-on, it steps through `5`, `6`,
  `7`, `8`, `9` and `11` during a defrost.
- **`derated_temp_ceiling`** (`0x2137`): the de-rating starts below -5 °C
  evaporating and follows two straight segments, not one.
- **Example configuration:**
  - `Heat Pump COP` is now `Heat Output` divided by `Electric Power
    Consumption`, and is still unavailable while the compressor is stopped.
  - `Flow/Return Calibration` is renamed `Flow-Return Calibration` (same
    entity ID in Home Assistant).
  - Sensors are grouped by topic, and every new sensor is included.
- **`REGISTERS.md`** is rewritten as a statement of the current findings:
  register tables per block, the state machines and sequences (start, stop,
  heating/hot-water changeover, defrost, the frost model and the defrost
  decision), the formulas behind the derived registers, how the machine
  behaves, and the open questions.

### Removed

- `flow_rate_secondary` (`0x2020`) - see Breaking changes.
- `Thermal Power Delivery` from the example configuration. `Heat Pump COP`
  now uses the `Heat Output` register instead. To keep an independent heat
  figure, add a template sensor computing `building_circuit_flow x delta_t x
  4.186 / 3600` (kW); unlike `Heat Output` it is not affected by the
  flow/return calibration.

### Upgrading

1. Remove `load_step`, `compressor_run_time` and `flow_rate_secondary` from
   your configuration.
2. Add `active_current` and `fan_target_stable_time` if you want those
   registers. They create new entities with new IDs, so Home Assistant keeps
   the old ones' history but does not carry it over.
3. Copy whichever new sensors you want from the example configuration.
4. If your configuration references `id(thermal_power_delivery)`, keep your
   own template sensor for it or switch to `heat_output`.
