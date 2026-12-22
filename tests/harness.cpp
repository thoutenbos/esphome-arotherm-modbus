// Host test harness: runs the real components/arotherm_modbus/arotherm_modbus.cpp
// (compiled against the stand-in ESPHome headers in tests/host/) on bytes
// read from stdin, and prints everything it publishes and logs. Driven by
// tests/run_tests.py; not meant to be used by hand, but it can be:
//
//   S 2007 D2C            register a sensor (index = order of S lines); FLAG
//                         as the scale makes it a binary sensor
//   T 214E COMPRESSOR_RAMP_STATE   register a text sensor (own index space)
//   B 01 03 20 00 00 22   feed bytes; the clock advances one 19200-baud
//                         character time (573 us) per byte
//   I 150000              advance the clock (bus idle), then do what loop() does
//                         when no byte has come in
//   N                     start over with a fresh component, same sensors
//   H 60000               heartbeat in ms for this component (after N);
//                         0 - publish every poll - until set
//   O 30000               timeout in ms for this component (after N); 0 - keep
//                         the last value - until set
//   V 5                   log level (5 DEBUG, 6 VERBOSE; VERBOSE after N)
//   D                     dump_config()
//   E                     echo "E" (marks the end of a case in the output)
//
// Output, one event per line, in the order the component produced them:
//
//   P <sensor index> <value>       1 or 0 for a flag, nan when unknown
//   X <text sensor index> <text>
//   C <0 or 1>            the "bus connected" binary sensor
//   K                     what was published since the last L line came from
//                         time passing, not from a message
//   L <level> <message>

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

#include "arotherm_modbus.h"
#include "esphome/components/logger/logger.h"
#include "esphome/core/log.h"

namespace esphome {

namespace logger {
static Logger the_logger;
Logger *global_logger = &the_logger;
}  // namespace logger

void test_log(int level, const char *tag, const char *format, ...) {
  if (level > logger::global_logger->get_log_level(tag))
    return;
  char buf[4096];
  va_list args;
  va_start(args, format);
  vsnprintf(buf, sizeof(buf), format, args);
  va_end(args);
  printf("L %c %s\n", "?EWICDV"[level], buf);
}

}  // namespace esphome

using esphome::arotherm_modbus::AroThermModbus;

namespace {

constexpr uint32_t BYTE_US = 573;  // 11 bits (8N1 + start) at 19200 baud

// Exposes the two protected entry points loop() uses; everything else is the
// real class.
class Harness : public AroThermModbus {
 public:
  using AroThermModbus::process_byte_;
  using AroThermModbus::check_timeouts_;
};

struct SensorDef {
  uint16_t reg;
  AroThermModbus::Scale scale;
  // Raw word meaning "no such sensor", or AroThermModbus::NO_SENTINEL.
  uint32_t no_value;
  bool flag;
};

AroThermModbus::Scale parse_scale(const std::string &s) {
  if (s == "RAW")
    return AroThermModbus::Scale::RAW;
  if (s == "URAW")
    return AroThermModbus::Scale::URAW;
  if (s == "DIV10")
    return AroThermModbus::Scale::DIV10;
  if (s == "DIV50")
    return AroThermModbus::Scale::DIV50;
  if (s == "DIV100")
    return AroThermModbus::Scale::DIV100;
  if (s == "DIV1000")
    return AroThermModbus::Scale::DIV1000;
  if (s == "D2C")
    return AroThermModbus::Scale::D2C;
  if (s == "F32")
    return AroThermModbus::Scale::F32;
  fprintf(stderr, "unknown scale %s\n", s.c_str());
  exit(2);
}

struct TextDef {
  uint16_t reg;
  AroThermModbus::TextKind kind;
};

AroThermModbus::TextKind parse_kind(const std::string &s) {
  if (s == "FIRMWARE_VERSION")
    return AroThermModbus::TextKind::FIRMWARE_VERSION;
  if (s == "COMPRESSOR_RAMP_STATE")
    return AroThermModbus::TextKind::COMPRESSOR_RAMP_STATE;
  if (s == "SERIAL_NUMBER")
    return AroThermModbus::TextKind::SERIAL_NUMBER;
  fprintf(stderr, "unknown text kind %s\n", s.c_str());
  exit(2);
}

}  // namespace

int main() {
  esphome::time::RealTimeClock clock;
  std::vector<SensorDef> defs;
  std::vector<std::unique_ptr<esphome::sensor::Sensor>> sensors;
  std::vector<std::unique_ptr<esphome::binary_sensor::BinarySensor>> flags;
  std::vector<TextDef> text_defs;
  std::vector<std::unique_ptr<esphome::text_sensor::TextSensor>> text_sensors;
  std::unique_ptr<Harness> component;
  esphome::binary_sensor::BinarySensor bus_connected;
  bus_connected.on_publish = [](bool v) { printf("C %d\n", v); };
  uint32_t now_us = 1000000;
  size_t publishes = 0;

  auto rebuild = [&]() {
    component = std::make_unique<Harness>();
    component->set_time(&clock);
    // Every poll published, so each ADU's publishes can be compared with the
    // reference decoder; cases that test change-only publishing send H.
    component->set_heartbeat_ms(0);
    component->set_timeout_ms(0);
    component->set_bus_connected_sensor(&bus_connected);
    now_us = 1000000;
    esphome::logger::global_logger->level = ESPHOME_LOG_LEVEL_VERBOSE;
    sensors.clear();
    flags.clear();
    for (size_t i = 0; i < defs.size(); i++) {
      if (defs[i].flag) {
        auto f = std::make_unique<esphome::binary_sensor::BinarySensor>();
        f->on_publish = [i, &publishes](bool v) {
          publishes++;
          printf("P %zu %d\n", i, v);
        };
        f->on_invalidate = [i, &publishes]() {
          publishes++;
          printf("P %zu nan\n", i);
        };
        component->add_binary_sensor(defs[i].reg, f.get());
        flags.push_back(std::move(f));
        continue;
      }
      auto s = std::make_unique<esphome::sensor::Sensor>();
      s->on_publish = [i, &publishes](float v) {
        publishes++;
        printf("P %zu %.6f\n", i, v);
      };
      component->add_sensor(defs[i].reg, defs[i].scale, s.get(), defs[i].no_value);
      sensors.push_back(std::move(s));
    }
    text_sensors.clear();
    for (size_t i = 0; i < text_defs.size(); i++) {
      auto s = std::make_unique<esphome::text_sensor::TextSensor>();
      s->on_publish = [i](const std::string &v) { printf("X %zu %s\n", i, v.c_str()); };
      component->add_text_sensor(text_defs[i].reg, text_defs[i].kind, s.get());
      text_sensors.push_back(std::move(s));
    }
  };
  rebuild();

  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::string cmd;
    if (!(in >> cmd))
      continue;
    if (cmd == "S") {
      // "S <reg> <SCALE> [no_value]"; the third field is absent for a sensor
      // with no "not fitted" word of its own.
      std::string reg, scale, no_value;
      in >> reg >> scale;
      const uint32_t nv = (in >> no_value) ? (uint32_t) std::stoul(no_value, nullptr, 16)
                                           : AroThermModbus::NO_SENTINEL;
      const bool flag = scale == "FLAG";
      defs.push_back({(uint16_t) std::stoul(reg, nullptr, 16),
                      flag ? AroThermModbus::Scale::RAW : parse_scale(scale), nv, flag});
      rebuild();
    } else if (cmd == "T") {
      std::string reg, kind;
      in >> reg >> kind;
      text_defs.push_back({(uint16_t) std::stoul(reg, nullptr, 16), parse_kind(kind)});
      rebuild();
    } else if (cmd == "B") {
      std::string hex;
      while (in >> hex) {
        now_us += BYTE_US;
        component->process_byte_((uint8_t) std::stoul(hex, nullptr, 16), now_us);
      }
    } else if (cmd == "I") {
      unsigned long us;
      in >> us;
      now_us += (uint32_t) us;
      const size_t before = publishes;
      component->check_timeouts_(now_us, true);
      if (publishes != before)
        printf("K\n");
    } else if (cmd == "H") {
      unsigned long ms;
      in >> ms;
      component->set_heartbeat_ms((uint32_t) ms);
    } else if (cmd == "O") {
      unsigned long ms;
      in >> ms;
      component->set_timeout_ms((uint32_t) ms);
    } else if (cmd == "V") {
      int level;
      in >> level;
      esphome::logger::global_logger->level = (uint8_t) level;
    } else if (cmd == "D") {
      component->dump_config();
    } else if (cmd == "N") {
      rebuild();
    } else if (cmd == "E") {
      printf("E\n");
    } else {
      fprintf(stderr, "unknown command %s\n", cmd.c_str());
      return 2;
    }
  }
  return 0;
}
