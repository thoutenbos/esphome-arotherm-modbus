"""
Hand-written scenarios for tests/run_tests.py: one per decoding rule, each
with the outcome spelled out explicitly. The captured datasets in
tests/data/ show the component works on real traffic; these pin down the
edges that real traffic only hits by chance.

A case is a list of byte chunks fed in order (with a bus-idle gap between
chunks; an int is extra bus idle in microseconds) and the exact (sensor key,
value) publishes expected, in order: 1 and 0 for the on and off of a flag
(BINARY_SENSORS), which come after a message's numbers. Cases run with every poll published,
unless they set "heartbeat_ms", and with no timeout, unless they set
"timeout_ms". Other optional expectations: "text", "unframed", "adus" (how many),
"incomplete" (messages given up on; none unless listed), "bus" (the "bus
connected" sensor), "dumps" (each ADU's regs=[...]), "config" (dump_config()).
"log_level" is ESPHome's number: 6 VERBOSE (default), 5 DEBUG, 3 INFO.
"""
import math
import struct

from modbus_ref import with_crc


def request(start, count):
    return with_crc(bytes([0x01, 0x03, start >> 8, start & 0xFF, count >> 8, count & 0xFF]))


def response(regs):
    body = bytes([0x01, 0x03, 2 * len(regs)])
    for r in regs:
        body += bytes([(r >> 8) & 0xFF, r & 0xFF])
    return with_crc(body)


def write(start, regs):
    body = bytes([0x01, 0x10, start >> 8, start & 0xFF, len(regs) >> 8, len(regs) & 0xFF, 2 * len(regs)])
    for r in regs:
        body += bytes([(r >> 8) & 0xFF, r & 0xFF])
    return with_crc(body)


def write_ack(start, count):
    return with_crc(bytes([0x01, 0x10, start >> 8, start & 0xFF, count >> 8, count & 0xFF]))


def block_2000(n):
    """n registers of a 0x2000 block: register 0x20xx holds xx * 16 + 1,
    so every D2C sensor reads xx + 1/16 and the source offset is obvious."""
    return [i * 16 + 1 for i in range(n)]


def expect_2000(n):
    """Publishes for block_2000(n) with the default sensor table."""
    d2c = lambda i: i + 1 / 16  # noqa: E731
    raw = lambda i: float(i * 16 + 1)  # noqa: E731
    div10 = lambda i: (i * 16 + 1) / 10  # noqa: E731
    div50 = lambda i: (i * 16 + 1) / 50  # noqa: E731
    div1000 = lambda i: (i * 16 + 1) / 1000  # noqa: E731
    table = [
        ("outdoor_mode", 0x00, raw),
        ("building_circuit_flow_target", 0x01, raw), ("compressor_speed_max", 0x02, div10), ("compressor_speed_min", 0x03, div10),
        # the flags at 0x04 and 0x06 are neither 0 nor 1 here, so not published
        ("test_program", 0x05, raw),
        ("compressor_inlet_temp", 0x07, d2c), ("compressor_outlet_temp", 0x08, d2c),
        ("eev_outlet_temp", 0x09, d2c), ("condenser_outlet_temp", 0x0A, d2c),
        ("air_inlet_temp", 0x0B, d2c), ("flow_temp", 0x0C, d2c), ("return_temp", 0x0D, d2c),
        ("low_pressure", 0x0E, div10), ("high_pressure", 0x0F, div10),
        ("compressor_speed", 0x10, div10), ("fan1_speed", 0x11, raw),
        ("water_pressure", 0x13, div10), ("building_circuit_flow", 0x14, raw), ("run_phase", 0x15, raw),
        ("compressor_power", 0x18, raw),
        ("mains_voltage", 0x1B, div50), ("active_current", 0x1C, div1000),
        ("compressor_motor_voltage", 0x1E, div50), ("compressor_motor_current", 0x1F, div1000),
        ("pump_flow_estimate", 0x20, raw),
    ]
    return [(k, f(off)) for k, off, f in table if off < n]


def block_2000_flow(flow_raw, n=34):
    """block_2000(n) with flow_temp (0x200C) set to a raw D2C word."""
    regs = block_2000(n)
    regs[0x0C] = flow_raw
    return regs


def block_2100():
    regs = [0xFFFF] * 98
    regs[0x00] = 9998       # fault_code: F.9998, read unsigned
    regs[0x0A] = 314        # status_code: S.314
    regs[0x1B] = 1234       # electric_power_consumption, W
    regs[0x1C] = 120        # holdoff_countdown, s
    regs[0x20] = 350        # eev_position
    regs[0x21] = 1          # lockout_flag
    regs[0x22] = 456        # compressor_speed_target, 45.6 rps
    regs[0x23] = 610        # fan_speed_target, rpm
    regs[0x26] = 600        # condensing_temp 37.5 C
    regs[0x28] = 0xFFB0     # evaporating_temp -5.0 C (signed)
    regs[0x29] = 64         # subcooling_target 4.0 K
    regs[0x2A] = 60         # subcooling 3.75 K
    regs[0x2C] = 0xFFDA     # superheat -2.375 K (signed)
    regs[0x2D] = 0xFF9C     # eev_position_status -10.0 % (signed)
    regs[0x2F] = 1          # tray_heater_active
    regs[0x31] = 0          # defrost_active
    regs[0x37] = 1276       # derated_temp_ceiling 79.75 C
    regs[0x42] = 70         # eev_min_position
    regs[0x44] = 3          # demand_state: running
    regs[0x45] = 41         # compressor_speed_stable_time, s
    regs[0x46] = 2373       # fan_target_stable_time, s
    regs[0x48] = 1          # defrost_reference_attempt
    regs[0x4B] = 3560       # frost_model_capacity_term
    regs[0x4C] = 40000      # time_since_defrost, s - above 32,767, so it must read unsigned
    regs[0x4E] = 9          # compressor_ramp_state: drive on, ramping up (text sensor)
    regs[0x4F] = 200        # drive_power_stage_temp 12.5 C
    regs[0x53] = 156        # drive_ambient_temp 9.75 C
    regs[0x56] = 299        # defrost_temp_difference_threshold 18.6875 K
    regs[0x57] = 0xFE20     # evaporating_temp_lower_limit -30.0 C (signed)
    regs[0x58] = 0          # defrost_trigger
    regs[0x3F:0x41] = [0x3E4C, 0xCCCD]  # compressor_slew_limit 0.2 rps/s
    regs[0x47] = 2907       # defrost_reference_heat_output, W
    regs[0x49] = 167        # defrost_capacity_loss_threshold 16.7 %
    regs[0x5C] = 150        # demand_window
    regs[0x60:0x62] = [0x4030, 0x0000]  # defrost_capacity_loss 2.75 %
    return regs


NUMBERS_2100 = [
    ("fault_code", 9998.0), ("status_code", 314.0), ("electric_power_consumption", 1234.0), ("holdoff_countdown", 120.0), ("eev_position", 350.0),
    ("compressor_speed_target", 45.6), ("fan_speed_target", 610.0), ("condensing_temp", 37.5),
    ("evaporating_temp", -5.0), ("subcooling_target", 4.0), ("subcooling", 3.75), ("superheat", -2.375), ("eev_position_status", -10.0),
    ("derated_temp_ceiling", 79.75), ("compressor_slew_limit", 0.2), ("eev_min_position", 70.0), ("demand_state", 3.0),
    ("compressor_speed_stable_time", 41.0), ("fan_target_stable_time", 2373.0),
    ("defrost_reference_heat_output", 2907.0), ("defrost_reference_attempt", 1.0),
    ("defrost_capacity_loss_threshold", 16.7), ("frost_model_capacity_term", 3560.0), ("time_since_defrost", 40000.0),
    ("drive_power_stage_temp", 12.5), ("drive_ambient_temp", 9.75), ("defrost_temp_difference_threshold", 18.6875),
    ("evaporating_temp_lower_limit", -30.0), ("defrost_trigger", 0.0), ("demand_window", 150.0),
    ("defrost_capacity_loss", 2.75),
]
FLAGS_2100 = [("lockout_flag", 1.0), ("tray_heater_active", 1.0), ("defrost_active", 0.0)]
EXPECT_2100 = NUMBERS_2100 + FLAGS_2100


def f32_regs(value):
    """The two registers (high word first) of a big-endian IEEE-754 single."""
    raw = struct.unpack(">HH", struct.pack(">f", value))
    return list(raw)


def block_2200(delta_t=1.8125, lockout=480.0, n=73):
    regs = [0] * 73
    regs[0x09:0x0B] = f32_regs(delta_t)   # delta_t, K
    regs[0x1D:0x1F] = f32_regs(lockout)   # lockout_duration, s
    return regs[:n]


def block_1100(calibration=0xFFFB):
    regs = [0, 300, 18000, 16, 0x8001, 0, 0, 0, 0, calibration, 0, 1, 1, 0, 0]
    return regs


def block_1000(n=26):
    regs = [0] * n
    regs[0x00] = 1          # demand_mode: space heating
    regs[0x02] = 300        # compressor_speed_command 30.0 rps
    regs[0x03] = 849        # building_pump_power 84.9 %
    regs[0x04] = 1          # episode_active
    regs[0x06] = 640        # condenser_inlet_temp 40.0 C (0x8000 on a monoblock)
    regs[0x09] = 0xFFB8     # outside_temp -4.5 C (signed)
    regs[0x0A] = 1213       # building_circuit_flow_split, l/h
    regs[0x12] = 1          # hot_water_mode_active
    regs[0x14] = 2604       # heat_output, W
    regs[0x18] = 0          # reinitialise_flag
    if n > 0x19:
        regs[0x19] = 35 * 16  # requested_flow_temp 35 C
    return regs


EXPECT_1000 = [
    ("demand_mode", 1.0), ("compressor_speed_command", 30.0), ("building_pump_power", 84.9),
    ("condenser_inlet_temp", 40.0), ("outside_temp", -4.5),
    ("building_circuit_flow_split", 1213.0), ("heat_output", 2604.0), ("requested_flow_temp", 35.0),
    ("episode_active", 1.0), ("hot_water_mode_active", 1.0), ("reinitialise_flag", 0.0),
]

def block_2100_ramp(state):
    regs = block_2100()
    regs[0x4E] = state
    return regs


def block_2200_version(n=73):
    regs = block_2200()
    regs[0x03:0x06] = [405, 4, 7]
    return regs[:n]


def block_1200(serial="21000000000000000000000000N8", n=25):
    """The 0x1200 write block around a 28-character serial (a made-up one)."""
    padded = (serial + "<" * 35)[:35]
    regs = [0xFFFF, 0xFFFF, 0x000A, ord(padded[0])]
    regs += [(ord(padded[i]) << 8) | ord(padded[i + 1]) for i in range(1, 35, 2)]
    regs += [1, 0, 0, 0xFFFF]
    return regs[:n]


def block_2100_no_fault():
    """0x2100 with no fault pending: 0xFFFF at 0x2100 is a state, not a
    missing sensor, so it is still published."""
    regs = block_2100()
    regs[0x00] = 0xFFFF
    regs[0x0A] = 0xFFFF     # nor a status code
    return regs


def block_1000_no_inlet(n=26):
    """A monoblock's 0x1000 block: no indoor unit, so 0x1006 is 0x8000."""
    regs = block_1000(n)
    regs[0x06] = 0x8000
    return regs


def block_2000_no_sensors(n=34):
    """0x2000 with two sensors absent: 0x2013 sends 0xFFFF (the water
    pressure this component names as that register's no_value) and 0x2007
    sends 0x8000, which every D2C register uses."""
    regs = block_2000(n)
    regs[0x13] = 0xFFFF
    regs[0x07] = 0x8000
    return regs


def expect_without(expect, *keys):
    return [(k, v) for k, v in expect if k not in keys]


# A Modbus exception response (function 0x83, code 2) and a frame for another
# slave: neither is a 0x03/0x10 message for slave 1, so neither is decoded.
EXCEPTION = with_crc(bytes([0x01, 0x83, 0x02]))
OTHER_SLAVE = with_crc(bytes([0x02, 0x03, 0x20, 0x00, 0x00, 0x22]))

CASES = [
    {
        "name": "0x8000 on a D2C register publishes nothing, so the entity stays unknown",
        "chunks": [write(0x1000, block_1000_no_inlet()), write_ack(0x1000, 26)],
        "publish": expect_without(EXPECT_1000, "condenser_inlet_temp"),
    },
    {
        "name": "a register's own no_value, and 0x8000, both publish nothing",
        "chunks": [request(0x2000, 34), response(block_2000_no_sensors())],
        "publish": expect_without(expect_2000(34), "water_pressure", "compressor_inlet_temp"),
    },
    {
        "name": "0xFFFF is still published where it is a state, not a missing sensor",
        "chunks": [request(0x2100, 98), response(block_2100_no_fault())],
        # 0x2100 itself reads 0xFFFF in all but a few of this machine's polls:
        # that is "no fault", and naming it no_value would hide the sensor.
        "publish": [("fault_code", 65535.0), ("status_code", 65535.0)] + EXPECT_2100[2:],
    },
    {
        "name": "bytes that are not a 0x03/0x10 message for slave 1 are logged as UNFRAMED, in order",
        "chunks": [request(0x2200, 73), EXCEPTION, OTHER_SLAVE, request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "unframed": EXCEPTION + OTHER_SLAVE,
        "adus": 3,
    },
    {
        "name": "text: serial number from the 0x1200 write block, padding dropped, published once",
        "chunks": [write(0x1200, block_1200()), write_ack(0x1200, 25),
                   write(0x1200, block_1200()), write_ack(0x1200, 25)],
        "publish": [],
        "text": [("serial_number", "21000000000000000000000000N8")],
    },
    {
        "name": "text: a serial number cut off by the end of its block is not published",
        "chunks": [write(0x1200, block_1200(n=20)), write_ack(0x1200, 20)],
        "publish": [],
        "text": [],
    },
    {
        "name": "text: firmware version from 0x2203-0x2205, published once while unchanged",
        "chunks": [request(0x2200, 73), response(block_2200_version()),
                   request(0x2200, 73), response(block_2200_version())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)] * 2,
        "text": [("firmware_version", "405.4.7")],
    },
    {
        "name": "text: a firmware version cut off by the end of its block is not published",
        "chunks": [request(0x2200, 5), response(block_2200_version(n=5))],
        "publish": [],
        "text": [],
    },
    {
        "name": "text: compressor ramp state follows the bitfield and republishes only on change",
        "chunks": [request(0x2100, 98), response(block_2100_ramp(5)),
                   request(0x2100, 98), response(block_2100_ramp(5)),
                   request(0x2100, 98), response(block_2100_ramp(17)),
                   request(0x2100, 98), response(block_2100_ramp(16)),
                   request(0x2100, 98), response(block_2100_ramp(0)),
                   request(0x2100, 98), response(block_2100_ramp(0x21))],
        "publish": EXPECT_2100 + NUMBERS_2100 * 5,  # the flags do not change
        "text": [("compressor_ramp_state", "At speed"), ("compressor_ramp_state", "Ramping down"),
                 ("compressor_ramp_state", "Ramping down to stop"), ("compressor_ramp_state", "Off"),
                 ("compressor_ramp_state", "drive on, bit 5")],
    },
    {
        "name": "0x2200 block: delta_t and lockout_duration are 32-bit floats over two registers",
        "chunks": [request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
    },
    {
        "name": "a float whose low word falls outside the block is not published",
        # A 10-register read of 0x2200 ends at 0x2209, the float's high word.
        "chunks": [request(0x2200, 10), response(block_2200(n=10))],
        "publish": [],
    },
    {
        "name": "a float that decodes to NaN or infinity is not published",
        "chunks": [request(0x2200, 73), response(block_2200(delta_t=float("nan"), lockout=float("inf")))],
        "publish": [],
    },
    {
        "name": "negative float, and a 73-register response with no request falls back to 0x2200",
        "chunks": [response(block_2200(delta_t=-0.0625))],
        "publish": [("delta_t", -0.0625), ("lockout_duration", 480.0)],
    },
    {
        "name": "0x1100 write block: flow_return_calibration is signed and /16 (-5 -> -0.3125 K)",
        "chunks": [write(0x1100, block_1100()), write_ack(0x1100, 15)],
        "publish": [("silent_mode_reduction", 30.0), ("flow_return_calibration", -0.3125),
                    ("silent_mode_active", 0.0)],
    },
    {
        "name": "0x1100 write block with 14 registers (Split plus) still carries the calibration",
        "chunks": [write(0x1100, block_1100(0)[:14]), write_ack(0x1100, 14)],
        "publish": [("silent_mode_reduction", 30.0), ("flow_return_calibration", 0.0),
                    ("silent_mode_active", 0.0)],
    },
    {
        "name": "read response attributed to its request (VWZ AI, 34 registers)",
        "chunks": [request(0x2000, 34), response(block_2000(34))],
        "publish": expect_2000(34),
    },
    {
        "name": "aroTHERM Split plus: 0x2000 read with 32 registers (PR #3)",
        "chunks": [request(0x2000, 32), response(block_2000(32))],
        "publish": expect_2000(32),
    },
    {
        "name": "aroTHERM plus + VWZ AI: 0x2000 read with 35 registers (issue #2)",
        "chunks": [request(0x2000, 35), response(block_2000(35))],
        "publish": expect_2000(35),
    },
    {
        "name": "response before any request falls back to the register count (boot)",
        "chunks": [response(block_2000(34))],
        "publish": expect_2000(34),
    },
    {
        "name": "response before any request with an unknown count is dropped",
        # 30 registers: not 34 or 32 (0x2000 on a VWZ AI and on a Split plus),
        # not 98, not 73, so there is nothing to attribute it to.
        "chunks": [response(block_2000(30))],
        "publish": [],
    },
    {
        "name": "a 32-register response before any request is the Split plus 0x2000 block",
        "chunks": [response(block_2000(32))],
        "publish": expect_2000(32),
    },
    {
        "name": "request lost: 98-register response after a 0x2000 request is still 0x2100",
        "chunks": [request(0x2000, 34), response(block_2100())],
        "publish": EXPECT_2100,
    },
    {
        "name": "request lost: response whose count matches neither request nor fallback is dropped",
        "chunks": [request(0x2000, 34), response(block_2000(30))],
        "publish": [],
    },
    {
        "name": "0x2100 block, signed values",
        "chunks": [request(0x2100, 98), response(block_2100())],
        "publish": EXPECT_2100,
    },
    {
        "name": "0x1000 write block, incl. building_circuit_flow_split (0x100A)",
        "chunks": [write(0x1000, block_1000()), write_ack(0x1000, 26)],
        "publish": EXPECT_1000,
    },
    {
        "name": "0x1000 write block with 25 registers (Split plus) has no requested_flow_temp",
        "chunks": [write(0x1000, block_1000(25)), write_ack(0x1000, 25)],
        "publish": [p for p in EXPECT_1000 if p[0] != "requested_flow_temp"],
    },
    {
        "name": "write ack and read request alone publish nothing",
        "chunks": [write_ack(0x1000, 26), request(0x2000, 34)],
        "publish": [],
    },
    {
        "name": "corrupted CRC is skipped and the framer resyncs on the next ADU",
        "chunks": [request(0x2000, 34),
                   response(block_2000(34))[:-1] + b"\x00",
                   request(0x2000, 34), response(block_2000(34))],
        "publish": expect_2000(34),
        "adus": 3,
    },
    {
        "name": "ADUs back to back in one chunk, with line noise in between",
        # "01 03 44" looks like the start of a 73-byte read response; the
        # framer has to give up on it once 73 bytes fail the CRC and find
        # the real ADUs inside those bytes.
        "chunks": [b"\x00\xff\x01\x03\x44" + request(0x2000, 34) + b"\x01" + response(block_2000(34))
                   + write(0x1000, block_1000())],
        "publish": expect_2000(34) + EXPECT_1000,
        "adus": 3,
    },
    {
        "name": "ADU trickling in one byte at a time",
        "chunks": [bytes([b]) for b in request(0x2100, 98) + response(block_2100())],
        "publish": EXPECT_2100,
    },
    {
        "name": "heartbeat: an unchanged block is published once",
        "heartbeat_ms": 60000,
        "chunks": [request(0x2000, 34), response(block_2000(34)), 1200000,
                   request(0x2000, 34), response(block_2000(34)), 1200000,
                   request(0x2200, 73), response(block_2200()), 1200000,
                   request(0x2200, 73), response(block_2200())],
        "publish": expect_2000(34) + [("delta_t", 1.8125), ("lockout_duration", 480.0)],
    },
    {
        "name": "heartbeat: only the registers that changed are published, floats included",
        "heartbeat_ms": 60000,
        "chunks": [request(0x2000, 34), response(block_2000(34)), 1200000,
                   request(0x2000, 34), response(block_2000_flow(0x2C0)), 1200000,
                   request(0x2200, 73), response(block_2200()), 1200000,
                   request(0x2200, 73), response(block_2200(delta_t=-0.0625))],
        "publish": expect_2000(34) + [("flow_temp", 44.0), ("delta_t", 1.8125), ("lockout_duration", 480.0),
                                      ("delta_t", -0.0625)],
    },
    {
        "name": "heartbeat: an unchanged value is republished once the heartbeat has passed",
        "heartbeat_ms": 60000,
        "chunks": [request(0x2200, 73), response(block_2200()), 30000000,
                   request(0x2200, 73), response(block_2200()), 30000000,
                   request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)] * 2,
    },
    {
        "name": "heartbeat: a change back to an earlier value is still a change",
        "heartbeat_ms": 60000,
        "chunks": [request(0x2200, 73), response(block_2200()),
                   request(0x2200, 73), response(block_2200(delta_t=2.0)),
                   request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0), ("delta_t", 2.0), ("delta_t", 1.8125)],
    },
    {
        "name": "a probe that fails after working becomes unknown once, and returns with its next value",
        "chunks": [request(0x2000, 34), response(block_2000_flow(0x2C0)),
                   request(0x2000, 34), response(block_2000_flow(0x8000)),
                   request(0x2000, 34), response(block_2000_flow(0x8000)),
                   request(0x2000, 34), response(block_2000_flow(0x2C0))],
        "publish": [(k, {0: 44.0, 1: math.nan, 3: 44.0}[n] if k == "flow_temp" else v)
                    for n in range(4) for k, v in expect_2000(34) if not (k == "flow_temp" and n == 2)],
    },
    {
        "name": "a float that turns into NaN becomes unknown once",
        "chunks": [request(0x2200, 73), response(block_2200()),
                   request(0x2200, 73), response(block_2200(delta_t=float("nan"))),
                   request(0x2200, 73), response(block_2200(delta_t=float("nan")))],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0), ("delta_t", math.nan),
                    ("lockout_duration", 480.0), ("lockout_duration", 480.0)],
    },
    {
        # The outdoor unit switched off: requests and writes go on, answers stop.
        "name": "timeout: only the registers that stopped coming in become unknown, and once",
        "heartbeat_ms": 600000,
        "timeout_ms": 30000,
        "chunks": [request(0x2200, 73), response(block_2200()), write(0x1000, block_1000())]
                  + [10000000, request(0x2200, 73), write(0x1000, block_1000())] * 8,
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)] + EXPECT_1000
                   + [("delta_t", math.nan), ("lockout_duration", math.nan)],
        "bus": [True, False],
    },
    {
        "name": "timeout: a silence just short of it changes nothing",
        "heartbeat_ms": 600000,
        "timeout_ms": 30000,
        "chunks": [request(0x2200, 73), response(block_2200()), 29500000] * 3,
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "bus": [True],
    },
    {
        "name": "timeout: when the bus returns, unchanged values are published again at once",
        "heartbeat_ms": 600000,
        "timeout_ms": 30000,
        "chunks": [request(0x2200, 73), response(block_2200()), 120000000,
                   request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0), ("delta_t", math.nan),
                    ("lockout_duration", math.nan), ("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "bus": [True, False, True],
    },
    {
        "name": "timeout 0: the last value is kept",
        "heartbeat_ms": 600000,
        "timeout_ms": 0,
        "chunks": [request(0x2200, 73), response(block_2200()), 120000000, 120000000],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "bus": [True],
    },
    {
        "name": "timeout: the ramp state becomes unknown, the firmware version does not",
        "heartbeat_ms": 600000,
        "timeout_ms": 30000,
        "chunks": [request(0x2200, 73), response(block_2200_version()),
                   request(0x2100, 98), response(block_2100_ramp(5)), 60000000, 60000000,
                   request(0x2100, 98), response(block_2100_ramp(5))],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)] + EXPECT_2100
                   + [(k, math.nan) for k, _ in NUMBERS_2100 + [("delta_t", 0), ("lockout_duration", 0)] + FLAGS_2100]
                   + EXPECT_2100,
        "text": [("firmware_version", "405.4.7"), ("compressor_ramp_state", "At speed"),
                 ("compressor_ramp_state", "unknown"), ("compressor_ramp_state", "At speed")],
        "bus": [True, False, True],
    },
    {
        "name": "bus connected: off if nothing has answered a timeout after boot, whatever is asked",
        "timeout_ms": 30000,
        "chunks": [request(0x2000, 34), 20000000, request(0x2000, 34), 20000000, request(0x2000, 34), 20000000],
        "publish": [],
        "bus": [False],
    },
    {
        # "01 03 44" claims 73 bytes; with the write behind it only 66 are
        # there, so the front never completes. All of it used to be dropped.
        "name": "a whole message stuck behind a damaged one is still decoded once the bus is idle",
        "chunks": [b"\x01\x03\x44\x00\x01" + write(0x1000, block_1000()), 150000],
        "publish": EXPECT_1000,
        "incomplete": [b"\x01\x03\x44\x00\x01"],
        "adus": 1,
    },
    {
        "name": "a message cut short with nothing behind it is reported whole",
        "chunks": [response(block_2000(34))[:20], 150000],
        "publish": [],
        "incomplete": [response(block_2000(34))[:20]],
        "adus": 0,
    },
    {
        "name": "a lone 0x00 between messages is not reported",
        "log_level": 5,
        "chunks": [b"\x00", 150000, request(0x2200, 73), response(block_2200()), b"\x00", 150000],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "unframed": b"",
        "adus": 2,
    },
    {
        "name": "log: the decoded registers are only spelled out at VERBOSE, not at DEBUG",
        "log_level": 5,
        "chunks": [request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "adus": 2,
        "dumps": ["", ""],
    },
    {
        "name": "log: nothing per message at INFO, and the sensors are published all the same",
        "log_level": 3,
        "chunks": [EXCEPTION, request(0x2200, 73), response(block_2200())],
        "publish": [("delta_t", 1.8125), ("lockout_duration", 480.0)],
        "unframed": b"",
        "adus": 0,
    },
    {
        "name": "dump_config() states the settings in use",
        "heartbeat_ms": 0,
        "timeout_ms": 45000,
        "chunks": [],
        "publish": [],
        "config": ["aroTHERM Modbus:", "  Heartbeat: every poll is published", "  Timeout: 45 s",
                   "  Sensors: 68 numeric, 9 binary, 3 text"],
    },
    {
        "name": "flags: published on change only, even with every poll published",
        "chunks": [request(0x2004, 3), response([0, 0, 0]), request(0x2004, 3), response([0, 0, 1]),
                   request(0x2004, 3), response([1, 0, 1]), request(0x2004, 3), response([0, 0, 0])],
        "publish": [("test_program", 0.0), ("test_step_complete", 0.0), ("defrost_sequence", 0.0),
                    ("test_program", 0.0), ("defrost_sequence", 1.0),
                    ("test_program", 0.0), ("test_step_complete", 1.0),
                    ("test_program", 0.0), ("test_step_complete", 0.0), ("defrost_sequence", 0.0)],
    },
    {
        # Not seen on a bus; a guard for units that have not been captured.
        "name": "flags: a word that is neither 0 nor 1 is unknown, once, and not on",
        "chunks": [c for word in (0xFFFF, 1, 0xFFFF, 2, 1) for c in (request(0x2005, 2), response([0, word]))],
        "publish": [("test_program", 0.0),
                    ("test_program", 0.0), ("defrost_sequence", 1.0),
                    ("test_program", 0.0), ("defrost_sequence", math.nan),
                    ("test_program", 0.0),
                    ("test_program", 0.0), ("defrost_sequence", 1.0)],
    },
]
