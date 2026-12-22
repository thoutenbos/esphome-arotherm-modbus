#!/usr/bin/env python3
"""
Compiles real firmware with `esphome compile`, for what the host tests cannot
see: the interrupt handler and UART setup, and the ESP-IDF headers they need,
which move between releases.

  arduino    the example arotherm-modbus.yaml as shipped
  esp-idf    every optional sensor on, on the ESP-IDF framework, and at the log
             level that compiles all of the message dump in
  esp32-s3   the other supported chip, on ESP-IDF
  minimal    esphome_config.py's minimal config: no time and no bus sensor

Nothing is flashed. Needs ESPHome installed (`pip install esphome`) and
network access: the first build downloads the toolchain. A few minutes each.

Usage: python3 tests/firmware_build.py [--work DIR] [VARIANT ...]
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

import esphome_config as config


def esp_idf(text):
    return config.replace(text, "type: arduino", "type: esp-idf")


VARIANTS = {
    "arduino": lambda text: text,
    "esp-idf": lambda text: config.replace(config.everything(esp_idf(text)), "level: INFO", "level: VERBOSE"),
    "esp32-s3": lambda text: config.esp32_s3(esp_idf(text)),
    "minimal": lambda text: config.minimal(esp_idf(text)),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variant", nargs="*", metavar="VARIANT", help="only these: " + ", ".join(VARIANTS))
    ap.add_argument("--work", metavar="DIR", help="build in DIR and keep it, so the next build is quicker")
    args = ap.parse_args()
    for name in args.variant:
        if name not in VARIANTS:
            ap.error("unknown variant %s" % name)

    example = config.local_source(open(config.EXAMPLE).read())
    failed = False
    with tempfile.TemporaryDirectory() as temporary:
        for name in args.variant or VARIANTS:
            path = config.write_config(args.work or temporary, name, VARIANTS[name](example))
            proc = subprocess.run(["esphome", "compile", path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors="replace")
            output = proc.stdout
            open(os.path.join(os.path.dirname(path), "build.log"), "w").write(output)
            # Warnings about this component's own files; ESPHome's are not ours to fix.
            warnings = sorted(set(re.findall(r"arotherm_modbus/arotherm_modbus\.\w+:\d+:\d+: warning: .*", output)))
            sizes = re.findall(r"^((?:RAM|Flash):.*)$", output, re.M)
            ok = proc.returncode == 0 and not warnings
            print("  %-4s %-9s %s" % ("ok" if ok else "FAIL", name,
                                      "; ".join(re.sub(r"\s*\[.*?\]\s*", " ", s) for s in sizes[-2:])), flush=True)
            if not ok:
                failed = True
                print("\n".join(warnings))
                if proc.returncode != 0:
                    print(output[-6000:])
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
