// Host-side stand-in for ESPHome's esphome/core/log.h: every ESP_LOGx call
// goes to esphome::test_log(), which tests/harness.cpp implements. Compiled in
// up to VERBOSE; what is printed is decided at run time, by the logger.
#pragma once

#include "esphome/core/defines.h"

#define ESPHOME_LOG_LEVEL_NONE 0
#define ESPHOME_LOG_LEVEL_ERROR 1
#define ESPHOME_LOG_LEVEL_WARN 2
#define ESPHOME_LOG_LEVEL_INFO 3
#define ESPHOME_LOG_LEVEL_CONFIG 4
#define ESPHOME_LOG_LEVEL_DEBUG 5
#define ESPHOME_LOG_LEVEL_VERBOSE 6
#define ESPHOME_LOG_LEVEL ESPHOME_LOG_LEVEL_VERBOSE

namespace esphome {
void test_log(int level, const char *tag, const char *format, ...) __attribute__((format(printf, 3, 4)));
}  // namespace esphome

#define ESP_LOGE(tag, ...) ::esphome::test_log(ESPHOME_LOG_LEVEL_ERROR, tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) ::esphome::test_log(ESPHOME_LOG_LEVEL_WARN, tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) ::esphome::test_log(ESPHOME_LOG_LEVEL_INFO, tag, __VA_ARGS__)
#define ESP_LOGCONFIG(tag, ...) ::esphome::test_log(ESPHOME_LOG_LEVEL_CONFIG, tag, __VA_ARGS__)
#define ESP_LOGD(tag, ...) ::esphome::test_log(ESPHOME_LOG_LEVEL_DEBUG, tag, __VA_ARGS__)
#define ESP_LOGV(tag, ...) ::esphome::test_log(ESPHOME_LOG_LEVEL_VERBOSE, tag, __VA_ARGS__)
