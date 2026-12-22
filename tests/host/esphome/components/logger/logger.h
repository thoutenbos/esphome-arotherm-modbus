// Host-side stand-in for ESPHome's logger: one level for every tag, which
// tests/harness.cpp sets.
#pragma once

#include <cstdint>

namespace esphome {
namespace logger {

class Logger {
 public:
  uint8_t get_log_level(const char *tag) {
    (void) tag;
    return this->level;
  }
  uint8_t level{6};
};

extern Logger *global_logger;

}  // namespace logger
}  // namespace esphome
