#!/usr/bin/env python3
"""
Runs `esphome config` on the example arotherm-modbus.yaml against the
component in this checkout (not the copy on GitHub `main` its
external_components block points at), in variants that must be accepted:

  vwz-ai       the example as shipped
  split-plus   without the sensors a Split plus has no data for, as SENSORS.md
               "Differences between units" describes
  everything   with every optional sensor switched on, the way the example says
               to: this is what checks the commented lines
  esp32-s3     on a pin an ESP32 does not have
  minimal      no time, no bus sensor, no timeout, three sensors
  one-in-list  the arotherm_modbus block written as a list of one

and in ones that must be refused, each with the message that says why. A
schema change in __init__.py that breaks either is caught. Needs ESPHome
installed (`pip install esphome`); dummy secrets are supplied.
firmware_build.py goes one step further and compiles them.

Usage: python3 tests/esphome_config.py
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = os.path.join(REPO, "arotherm-modbus.yaml")

SECRETS = """wifi_ssid: test
wifi_password: testtest
api_encryption_key: "%s"
ota_password: test
"""

SPLIT_PLUS_DROPPED = ("water_pressure", "building_circuit_flow", "requested_flow_temp")
OPTIONAL = "  # 3. Optional sensors"
CALCULATED = "\n# --- Calculated values"


def local_source(text):
    components = os.path.join(REPO, "components")
    text = text.replace("type: git", "type: local")
    text = re.sub(r"url: \S+", "path: " + components, text)
    # an already-local source, relative to the example's own directory
    text = re.sub(r"(\n\s+)path: components\s*\n", r"\1path: " + components + "\n", text)
    return re.sub(r"\n\s+ref: \S+", "", text)


def split_plus(text):
    out, skipping = [], False
    for line in text.splitlines():
        m = re.match(r"^  ([a-z0-9_]+):\s*$", line)
        if m:
            skipping = m.group(1) in SPLIT_PLUS_DROPPED
        elif not line.startswith("    "):
            skipping = False
        if not skipping:
            out.append(line)
    return "\n".join(out) + "\n"


def everything(text):
    """Every optional sensor switched on. Lines that start with ## are text."""
    start, end = text.index(OPTIONAL), text.index(CALCULATED)
    text = (text[:start] + re.sub(r"^  # ( *(?:- )?[a-z0-9_]+:.*)$", r"  \1", text[start:end], flags=re.M)
            + text[end:])
    start, end = text.index("  # - platform: template"), text.index("\ntext_sensor:")
    return text[:start] + re.sub(r"^  # ", "  ", text[start:end], flags=re.M) + text[end:]


def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("%r occurs %d times in the example" % (old, text.count(old)))
    return text.replace(old, new)


def on_board(text, board, variant, pin):
    text = replace(text, "board: esp32dev", "board: %s\n  variant: %s" % (board, variant))
    return replace(text, "rx_pin: 21", "rx_pin: %d" % pin)


def esp32_s3(text):
    return on_board(text, "esp32-s3-devkitc-1", "esp32s3", 47)


def component_block(text, block):
    """The example up to its time: block, with its own arotherm_modbus: block."""
    return text[:text.index("\ntime:\n")] + "\n" + block


def minimal(text):
    return component_block(text, """arotherm_modbus:
  rx_pin: 21
  timeout: 0s
  flow_temp:
    name: "Flow Temp"
  delta_t:
    name: "Delta T"
  fault_code:
    name: "Fault Code"
""")


def accepted(example):
    """{name: config}"""
    return {
        "vwz-ai": example,
        "split-plus": split_plus(example),
        "everything": everything(example),
        "esp32-s3": esp32_s3(example),
        "minimal": minimal(example),
        "one-in-list": component_block(example, "arotherm_modbus:\n  - rx_pin: 21\n"),
    }


def refused(example):
    """{name: (config, part of the message)}"""
    return {
        "two receivers": (component_block(example, "arotherm_modbus:\n  - rx_pin: 21\n  - rx_pin: 22\n"),
                          "supports a maximum of 1"),
        "a chip without UART2": (on_board(example, "esp32-c3-devkitm-1", "esp32c3", 5), "UART2"),
        "a pin the flash uses": (replace(example, "rx_pin: 21", "rx_pin: 7"), "flash interface"),
        "a pin that does not exist": (replace(example, "rx_pin: 21", "rx_pin: 47"), "rx_pin"),
        "a timeout shorter than the bus's own pauses": (replace(example, "timeout: 30s", "timeout: 2s"), "at least"),
        "a timeout past the clock's range": (replace(example, "timeout: 30s", "timeout: 2h"), "at most"),
        "a bus sensor that could never switch off": (replace(example, "timeout: 30s", "timeout: 0s"),
                                                     "would never switch off"),
    }


def write_config(work, name, text):
    """-> path of the config, in a directory of its own with dummy secrets."""
    directory = os.path.join(work, re.sub(r"\W+", "-", name))
    os.makedirs(directory, exist_ok=True)
    key = base64.b64encode(os.urandom(32)).decode()  # ESPHome rejects an all-zero key
    open(os.path.join(directory, "secrets.yaml"), "w").write(SECRETS % key)
    path = os.path.join(directory, "arotherm-modbus.yaml")
    open(path, "w").write(text)
    return path


def main():
    example = local_source(open(EXAMPLE).read())
    failed = False
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(os.cpu_count()) as pool:
        def check(name, text, message=None):
            proc = subprocess.run(["esphome", "config", write_config(work, name, text)],
                                  capture_output=True, text=True)
            output = proc.stdout + proc.stderr
            ok = proc.returncode == 0 if message is None else proc.returncode != 0 and message in output
            return ok, output

        jobs = []
        for name, text in accepted(example).items():
            jobs.append(("accepts " + name, pool.submit(check, name, text)))
        for name, (text, message) in refused(example).items():
            jobs.append(("refuses " + name, pool.submit(check, name, text, message)))
        for label, job in jobs:
            ok, output = job.result()
            print("  %-4s %s" % ("ok" if ok else "FAIL", label))
            if not ok:
                failed = True
                print(output[-4000:])
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
