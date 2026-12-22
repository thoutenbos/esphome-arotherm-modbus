// Host-side stand-in for ESPHome's binary_sensor::BinarySensor: hands every
// published state to an optional callback.
#pragma once

#include <functional>

namespace esphome {
namespace binary_sensor {

class BinarySensor {
 public:
  void publish_state(bool state) {
    this->state = state;
    if (this->on_publish)
      this->on_publish(state);
  }
  // ESPHome's way to make a binary sensor unknown.
  void invalidate_state() {
    if (this->on_invalidate)
      this->on_invalidate();
  }
  bool state{false};
  std::function<void(bool)> on_publish;
  std::function<void()> on_invalidate;
};

}  // namespace binary_sensor
}  // namespace esphome
