from __future__ import annotations

from dataclasses import dataclass

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import pins
from esphome.components import binary_sensor, esp32, sensor, text_sensor, time
from esphome.const import (
    CONF_ID,
    CONF_TIME_ID,
    CONF_TIMEOUT,
    DEVICE_CLASS_CONNECTIVITY,
    DEVICE_CLASS_CURRENT,
    DEVICE_CLASS_DURATION,
    DEVICE_CLASS_POWER,
    DEVICE_CLASS_PRESSURE,
    DEVICE_CLASS_TEMPERATURE,
    DEVICE_CLASS_TEMPERATURE_DELTA,
    DEVICE_CLASS_VOLTAGE,
    DEVICE_CLASS_VOLUME_FLOW_RATE,
    ENTITY_CATEGORY_DIAGNOSTIC,
    STATE_CLASS_MEASUREMENT,
    UNIT_CELSIUS,
    UNIT_KELVIN,
    UNIT_LITRE_PER_HOUR,
    UNIT_PERCENT,
    UNIT_VOLT,
    UNIT_WATT,
)

CODEOWNERS = ["@thoutenbos"]
AUTO_LOAD = ["binary_sensor", "sensor", "text_sensor"]
# The receiver is tied to UART2, so there is room for one. 1 rather than False:
# a config that writes its single entry as a list stays valid.
MULTI_CONF = 1

arotherm_modbus_ns = cg.esphome_ns.namespace("arotherm_modbus")
AroThermModbus = arotherm_modbus_ns.class_("AroThermModbus", cg.Component)
Scale = arotherm_modbus_ns.enum("AroThermModbus::Scale", is_class=True)
TextKind = arotherm_modbus_ns.enum("AroThermModbus::TextKind", is_class=True)

CONF_RX_PIN = "rx_pin"
CONF_BAUD_RATE = "baud_rate"
CONF_HEARTBEAT = "heartbeat"
CONF_BUS_CONNECTED = "bus_connected"


@dataclass(frozen=True)
class SensorDef:
    key: str
    register: int
    scale: str  # "raw", "uraw", "div10", "div50", "div100", "div1000", "d2c" or "f32" - see AroThermModbus::Scale
    unit: str | None = None
    device_class: str | None = None
    accuracy_decimals: int = 2
    icon: str = "mdi:help-circle-outline"
    # Raw word meaning "this unit has no such sensor". The entity is unknown
    # while it is sent, instead of showing a scaled sentinel. `d2c` treats
    # 0x8000 this way without being told, because -2048 C is not a reading
    # any probe produces; set this for the other scales, where 0xFFFF is the usual spelling. Leave it None where the
    # value is a legitimate state: 0x2100 reads 0xFFFF in 429,439 of 430,252
    # polls here, and that is "no fault", not "no sensor".
    no_value: int | None = None
    # False for a code: its average means nothing, so Home Assistant should not
    # keep long-term statistics of it.
    measurement: bool = True


# Must match AroThermModbus::NO_SENTINEL: outside uint16_t, so no register
# value can collide with it.
_NO_SENTINEL = 0x10000

_SCALE_CODE = {"raw": Scale.RAW, "uraw": Scale.URAW, "div10": Scale.DIV10, "div100": Scale.DIV100,
               "div50": Scale.DIV50, "div1000": Scale.DIV1000, "d2c": Scale.D2C, "f32": Scale.F32}

SENSORS = [
    SensorDef("demand_mode", 0x1000, "raw", None, None, 0, "mdi:motion-play-outline", measurement=False),
    SensorDef("compressor_speed_command", 0x1002, "div10", "rps", None, 1, "mdi:send-clock-outline"),
    SensorDef("building_pump_power", 0x1003, "div10", UNIT_PERCENT, None, 1, "mdi:pump"),
    SensorDef("condenser_inlet_temp", 0x1006, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2,
              "mdi:thermometer-chevron-up"),
    SensorDef("outside_temp", 0x1009, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("building_circuit_flow_split", 0x100A, "raw", UNIT_LITRE_PER_HOUR, DEVICE_CLASS_VOLUME_FLOW_RATE, 0, "mdi:pump"),
    SensorDef("heat_output", 0x1014, "uraw", UNIT_WATT, DEVICE_CLASS_POWER, 0, "mdi:radiator"),
    SensorDef("requested_flow_temp", 0x1019, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("silent_mode_reduction", 0x1101, "div10", UNIT_PERCENT, None, 1, "mdi:volume-low"),
    SensorDef("flow_return_calibration", 0x1109, "d2c", UNIT_KELVIN, DEVICE_CLASS_TEMPERATURE_DELTA, 4, "mdi:tune-variant"),
    SensorDef("outdoor_mode", 0x2000, "raw", None, None, 0, "mdi:motion-play-outline", measurement=False),
    SensorDef("building_circuit_flow_target", 0x2001, "raw", UNIT_LITRE_PER_HOUR, DEVICE_CLASS_VOLUME_FLOW_RATE, 0, "mdi:pump"),
    SensorDef("compressor_speed_max", 0x2002, "div10", "rps", None, 1, "mdi:arrow-collapse-up"),
    SensorDef("compressor_speed_min", 0x2003, "div10", "rps", None, 1, "mdi:arrow-collapse-down"),
    SensorDef("test_program", 0x2005, "raw", None, None, 0, "mdi:wrench-clock", measurement=False),
    SensorDef("compressor_inlet_temp", 0x2007, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("compressor_outlet_temp", 0x2008, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("eev_outlet_temp", 0x2009, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("condenser_outlet_temp", 0x200A, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("air_inlet_temp", 0x200B, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("flow_temp", 0x200C, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("return_temp", 0x200D, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("low_pressure", 0x200E, "div10", "bar", DEVICE_CLASS_PRESSURE, 2, "mdi:gauge"),
    SensorDef("high_pressure", 0x200F, "div10", "bar", DEVICE_CLASS_PRESSURE, 2, "mdi:gauge"),
    SensorDef("compressor_speed", 0x2010, "div10", "rps", None, 1, "mdi:sync"),
    SensorDef("fan1_speed", 0x2011, "raw", "rpm", None, 1, "mdi:fan"),
    SensorDef("water_pressure", 0x2013, "div10", "bar", DEVICE_CLASS_PRESSURE, 2, "mdi:gauge",
              no_value=0xFFFF),
    SensorDef("building_circuit_flow", 0x2014, "raw", UNIT_LITRE_PER_HOUR, DEVICE_CLASS_VOLUME_FLOW_RATE, 0, "mdi:pump"),
    SensorDef("run_phase", 0x2015, "raw", None, None, 0, "mdi:state-machine", measurement=False),
    SensorDef("compressor_power", 0x2018, "raw", UNIT_WATT, DEVICE_CLASS_POWER, 0, "mdi:engine"),
    SensorDef("mains_voltage", 0x201B, "div50", UNIT_VOLT, DEVICE_CLASS_VOLTAGE, 0, "mdi:sine-wave"),
    SensorDef("active_current", 0x201C, "div1000", "A", DEVICE_CLASS_CURRENT, 2, "mdi:current-ac"),
    SensorDef("compressor_motor_voltage", 0x201E, "div50", UNIT_VOLT, DEVICE_CLASS_VOLTAGE, 0, "mdi:flash-triangle-outline"),
    SensorDef("compressor_motor_current", 0x201F, "div1000", "A", DEVICE_CLASS_CURRENT, 2, "mdi:engine-outline"),
    SensorDef("pump_flow_estimate", 0x2020, "raw", UNIT_LITRE_PER_HOUR, DEVICE_CLASS_VOLUME_FLOW_RATE, 0, "mdi:pump"),
    SensorDef("fault_code", 0x2100, "uraw", None, None, 0, "mdi:alert-circle-outline", measurement=False),
    SensorDef("status_code", 0x210A, "uraw", None, None, 0, "mdi:information-outline", measurement=False),
    SensorDef("electric_power_consumption", 0x211B, "raw", UNIT_WATT, DEVICE_CLASS_POWER, 0, "mdi:lightning-bolt"),
    SensorDef("holdoff_countdown", 0x211C, "raw", "s", DEVICE_CLASS_DURATION, 0, "mdi:timer-sand-complete"),
    SensorDef("eev_position", 0x2120, "raw", "steps", None, 0, "mdi:valve"),
    SensorDef("compressor_speed_target", 0x2122, "div10", "rps", None, 1, "mdi:sync-circle"),
    SensorDef("fan_speed_target", 0x2123, "raw", "rpm", None, 0, "mdi:fan-clock"),
    SensorDef("condensing_temp", 0x2126, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer-chevron-up"),
    SensorDef("evaporating_temp", 0x2128, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:snowflake-thermometer"),
    SensorDef("subcooling_target", 0x2129, "d2c", UNIT_KELVIN, DEVICE_CLASS_TEMPERATURE_DELTA, 2, "mdi:target"),
    SensorDef("subcooling", 0x212A, "d2c", UNIT_KELVIN, DEVICE_CLASS_TEMPERATURE_DELTA, 2, "mdi:thermometer"),
    SensorDef("superheat", 0x212C, "d2c", UNIT_KELVIN, DEVICE_CLASS_TEMPERATURE_DELTA, 2, "mdi:thermometer"),
    SensorDef("eev_position_status", 0x212D, "div10", UNIT_PERCENT, None, 1, "mdi:valve"),
    SensorDef("derated_temp_ceiling", 0x2137, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:arrow-collapse-down"),
    SensorDef("compressor_slew_limit", 0x213F, "f32", "rps/s", None, 1, "mdi:speedometer-slow"),
    SensorDef("eev_min_position", 0x2142, "raw", "steps", None, 0, "mdi:valve-closed"),
    SensorDef("demand_state", 0x2144, "raw", None, None, 0, "mdi:ray-start-end", measurement=False),
    SensorDef("compressor_speed_stable_time", 0x2145, "uraw", "s", DEVICE_CLASS_DURATION, 0, "mdi:timer-check-outline"),
    SensorDef("fan_target_stable_time", 0x2146, "uraw", "s", DEVICE_CLASS_DURATION, 0, "mdi:fan-clock"),
    SensorDef("defrost_reference_heat_output", 0x2147, "uraw", UNIT_WATT, DEVICE_CLASS_POWER, 0, "mdi:radiator"),
    SensorDef("defrost_reference_attempt", 0x2148, "raw", None, None, 0, "mdi:counter"),
    SensorDef("defrost_capacity_loss_threshold", 0x2149, "div10", UNIT_PERCENT, None, 1, "mdi:snowflake-alert"),
    SensorDef("frost_model_capacity_term", 0x214B, "uraw", None, None, 0, "mdi:snowflake-variant"),
    SensorDef("time_since_defrost", 0x214C, "uraw", "s", DEVICE_CLASS_DURATION, 0, "mdi:timer-sand"),
    SensorDef("drive_power_stage_temp", 0x214F, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer-lines"),
    SensorDef("drive_ambient_temp", 0x2153, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2, "mdi:thermometer"),
    SensorDef("defrost_temp_difference_threshold", 0x2156, "d2c", UNIT_KELVIN, DEVICE_CLASS_TEMPERATURE_DELTA, 2,
              "mdi:thermometer-alert"),
    SensorDef("evaporating_temp_lower_limit", 0x2157, "d2c", UNIT_CELSIUS, DEVICE_CLASS_TEMPERATURE, 2,
              "mdi:arrow-collapse-down"),
    SensorDef("defrost_trigger", 0x2158, "raw", None, None, 0, "mdi:snowflake-alert", measurement=False),
    SensorDef("demand_window", 0x215C, "raw", None, None, 0, "mdi:timer-lock-outline"),
    SensorDef("defrost_capacity_loss", 0x2160, "f32", UNIT_PERCENT, None, 2, "mdi:snowflake-melt"),
    SensorDef("delta_t", 0x2209, "f32", UNIT_KELVIN, DEVICE_CLASS_TEMPERATURE_DELTA, 3, "mdi:delta"),
    SensorDef("lockout_duration", 0x221D, "f32", "s", DEVICE_CLASS_DURATION, 0, "mdi:timer-lock-outline"),
]


@dataclass(frozen=True)
class TextSensorDef:
    key: str
    register: int
    kind: str  # "firmware_version", "compressor_ramp_state" or "serial_number" - see AroThermModbus::TextKind
    icon: str = "mdi:help-circle-outline"


_KIND_CODE = {"firmware_version": TextKind.FIRMWARE_VERSION,
              "compressor_ramp_state": TextKind.COMPRESSOR_RAMP_STATE,
              "serial_number": TextKind.SERIAL_NUMBER}

TEXT_SENSORS = [
    TextSensorDef("serial_number", 0x1203, "serial_number", "mdi:barcode"),
    TextSensorDef("compressor_ramp_state", 0x214E, "compressor_ramp_state", "mdi:chart-bell-curve-cumulative"),
    TextSensorDef("firmware_version", 0x2203, "firmware_version", "mdi:chip"),
]


@dataclass(frozen=True)
class BinarySensorDef:
    """A register that only ever holds 0 or 1."""

    key: str
    register: int
    icon: str = "mdi:help-circle-outline"


BINARY_SENSORS = [
    BinarySensorDef("episode_active", 0x1004, "mdi:play-circle-outline"),
    BinarySensorDef("hot_water_mode_active", 0x1012, "mdi:water-boiler"),
    BinarySensorDef("reinitialise_flag", 0x1018, "mdi:restart-alert"),
    BinarySensorDef("silent_mode_active", 0x110D, "mdi:volume-low"),
    BinarySensorDef("test_step_complete", 0x2004, "mdi:wrench-check-outline"),
    BinarySensorDef("defrost_sequence", 0x2006, "mdi:snowflake-alert"),
    BinarySensorDef("lockout_flag", 0x2121, "mdi:lock-outline"),
    BinarySensorDef("tray_heater_active", 0x212F, "mdi:heating-coil"),
    BinarySensorDef("defrost_active", 0x2131, "mdi:snowflake-melt"),
]

_ALL_KEYS = [d.key for d in SENSORS + BINARY_SENSORS + TEXT_SENSORS]
assert len(set(_ALL_KEYS)) == len(_ALL_KEYS), "duplicate sensor key"


def _sensor_schema(sensor_def: SensorDef):
    kwargs = {"accuracy_decimals": sensor_def.accuracy_decimals, "icon": sensor_def.icon}
    if sensor_def.measurement:
        kwargs["state_class"] = STATE_CLASS_MEASUREMENT
    if sensor_def.unit is not None:
        kwargs["unit_of_measurement"] = sensor_def.unit
    if sensor_def.device_class is not None:
        kwargs["device_class"] = sensor_def.device_class
    return sensor.sensor_schema(**kwargs)


def _timeout(value):
    value = cv.positive_time_period_milliseconds(value)
    # The bus repeats every register about every 1.2 s, and now and then takes
    # a few seconds over it. The upper limit is the clock's, as for heartbeat.
    if value.total_milliseconds != 0:
        cv.Range(min=cv.TimePeriod(seconds=10), max=cv.TimePeriod(minutes=30))(value)
    return value


def _bus_connected_needs_timeout(config):
    if CONF_BUS_CONNECTED in config and config[CONF_TIMEOUT].total_milliseconds == 0:
        raise cv.Invalid(f"{CONF_BUS_CONNECTED} would never switch off with {CONF_TIMEOUT}: 0s",
                         path=[CONF_BUS_CONNECTED])
    return config


CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(AroThermModbus),
            # Only for the timestamps in the log.
            cv.Optional(CONF_TIME_ID): cv.use_id(time.RealTimeClock),
            cv.Required(CONF_RX_PIN): pins.internal_gpio_input_pin_number,
            cv.Optional(CONF_BAUD_RATE, default=19200): cv.int_range(min=1200, max=921600),
            # Unchanged values are republished this often; changes go out at
            # once. 0s publishes every poll. Capped because the bus clock it
            # is measured on wraps every 71 minutes.
            cv.Optional(CONF_HEARTBEAT, default="60s"): cv.All(
                cv.positive_time_period_milliseconds,
                cv.Range(max=cv.TimePeriod(minutes=30)),
            ),
            # A sensor becomes unknown when its register has not come by for
            # this long. 0s keeps the last value for good.
            cv.Optional(CONF_TIMEOUT, default="30s"): _timeout,
            cv.Optional(CONF_BUS_CONNECTED): binary_sensor.binary_sensor_schema(
                device_class=DEVICE_CLASS_CONNECTIVITY,
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            ),
            **{cv.Optional(d.key): _sensor_schema(d) for d in SENSORS},
            **{cv.Optional(d.key): binary_sensor.binary_sensor_schema(icon=d.icon) for d in BINARY_SENSORS},
            **{cv.Optional(d.key): text_sensor.text_sensor_schema(icon=d.icon) for d in TEXT_SENSORS},
        }
    ).extend(cv.COMPONENT_SCHEMA),
    # The variants that have a UART2, less the ESP32-P4, which has not been
    # tried.
    esp32.only_on_variant(
        supported=[esp32.VARIANT_ESP32, esp32.VARIANT_ESP32S3],
        msg_prefix="arotherm_modbus receives on UART2, which",
    ),
    _bus_connected_needs_timeout,
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)

    cg.add(var.set_rx_pin(config[CONF_RX_PIN]))
    cg.add(var.set_baud_rate(config[CONF_BAUD_RATE]))
    cg.add(var.set_heartbeat_ms(config[CONF_HEARTBEAT].total_milliseconds))

    cg.add(var.set_timeout_ms(config[CONF_TIMEOUT].total_milliseconds))

    if CONF_TIME_ID in config:
        time_ = await cg.get_variable(config[CONF_TIME_ID])
        cg.add(var.set_time(time_))

    if CONF_BUS_CONNECTED in config:
        sens = await binary_sensor.new_binary_sensor(config[CONF_BUS_CONNECTED])
        cg.add(var.set_bus_connected_sensor(sens))

    for sensor_def in SENSORS:
        if sensor_def.key in config:
            sens = await sensor.new_sensor(config[sensor_def.key])
            no_value = _NO_SENTINEL if sensor_def.no_value is None else sensor_def.no_value
            cg.add(var.add_sensor(sensor_def.register, _SCALE_CODE[sensor_def.scale], sens, no_value))

    for binary_def in BINARY_SENSORS:
        if binary_def.key in config:
            sens = await binary_sensor.new_binary_sensor(config[binary_def.key])
            cg.add(var.add_binary_sensor(binary_def.register, sens))

    for text_def in TEXT_SENSORS:
        if text_def.key in config:
            sens = await text_sensor.new_text_sensor(config[text_def.key])
            cg.add(var.add_text_sensor(text_def.register, _KIND_CODE[text_def.kind], sens))
