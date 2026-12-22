#pragma once

#include <atomic>
#include <cstdint>
#include <cstring>
#include <vector>

#include "esphome/core/component.h"
#include "esphome/core/defines.h"
#include "esphome/components/binary_sensor/binary_sensor.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#ifdef USE_TIME
#include "esphome/components/time/real_time_clock.h"
#endif

namespace esphome {
namespace arotherm_modbus {

class AroThermModbus : public Component {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;

  void set_rx_pin(int pin) { this->rx_pin_ = pin; }
  void set_baud_rate(uint32_t baud) { this->baud_rate_ = baud; }
#ifdef USE_TIME
  // Only used for the timestamps in the log; they read "??" without it.
  void set_time(time::RealTimeClock *time) { this->time_ = time; }
#endif
  // A numeric sensor is published when its register changes, and otherwise
  // again once this much time has passed since its last publish. 0 publishes
  // every poll (about every 1.2 s), as versions before 0.11 did.
  void set_heartbeat_ms(uint32_t ms) { this->heartbeat_us_ = ms * 1000u; }
  // A sensor whose register has not been seen for this long becomes unknown.
  // Tracked per register, because the blocks fail separately: with the
  // outdoor unit off, the indoor unit keeps writing its own. 0 keeps the last
  // value for good.
  void set_timeout_ms(uint32_t ms) { this->timeout_us_ = ms * 1000u; }
  // On while the outdoor unit answers read requests, which takes both units
  // and the bus between them; off after the timeout without an answer.
  void set_bus_connected_sensor(binary_sensor::BinarySensor *sensor) { this->bus_connected_sensor_ = sensor; }

  enum class Scale : uint8_t {
    RAW,
    // As RAW, but the register is read as unsigned: timers and powers that
    // run past 32,767.
    URAW,
    DIV10,
    DIV50,
    DIV100,
    DIV1000,
    D2C,
    // Big-endian IEEE-754 single spanning THIS register and the next one.
    F32,
  };

  // A raw word that is outside uint16_t, so it can be stored in the same
  // field as a real "no sensor" value without ever matching one. Must match
  // _NO_SENTINEL in __init__.py.
  static constexpr uint32_t NO_SENTINEL = 0x10000;

  // `no_value` is the raw word this unit sends when the sensor behind the
  // register is not fitted. The entity is unknown for as long as it is sent,
  // rather than carrying a scaled sentinel.
  void add_sensor(uint16_t register_address, Scale scale, sensor::Sensor *sensor,
                  uint32_t no_value = NO_SENTINEL) {
    this->sensors_.push_back({register_address, scale, sensor, no_value, false, 0, 0, 0});
  }

  // A 0/1 register. No other word has been seen in one; should another unit
  // send one, the entity is unknown rather than on.
  void add_binary_sensor(uint16_t register_address, binary_sensor::BinarySensor *sensor) {
    this->binary_sensors_.push_back({register_address, sensor, false, false, 0});
  }

  // Registers published as text rather than as a number.
  enum class TextKind : uint8_t {
    // Three consecutive registers, "major.minor.patch".
    FIRMWARE_VERSION,
    // The compressor ramp bitfield at 0x214E, spelled out.
    COMPRESSOR_RAMP_STATE,
    // 28 ASCII characters: the low byte of this register, then both bytes of
    // each of the next 17, padded with '<'.
    SERIAL_NUMBER,
  };

  void add_text_sensor(uint16_t register_address, TextKind kind, text_sensor::TextSensor *sensor) {
    this->text_sensors_.push_back({register_address, kind, sensor, false, "", 0});
  }

 protected:
  static constexpr uint8_t SLAVE_ADDRESS = 0x01;
  enum FunctionCode : uint8_t {
    FUNCTION_READ_HOLDING_REGISTERS = 0x03,
    FUNCTION_WRITE_MULTIPLE_REGISTERS = 0x10,
  };
  static constexpr size_t ADU_ADDRESS_LEN = 1;
  static constexpr size_t ADU_FUNCTION_LEN = 1;
  static constexpr size_t ADU_REGISTER_FIELD_LEN = 2;
  static constexpr size_t ADU_BYTE_COUNT_LEN = 1;
  static constexpr size_t ADU_CRC_LEN = 2;
  static constexpr size_t FIXED_ADU_LEN =
      ADU_ADDRESS_LEN + ADU_FUNCTION_LEN + ADU_REGISTER_FIELD_LEN + ADU_REGISTER_FIELD_LEN + ADU_CRC_LEN;
  static constexpr size_t READ_RESPONSE_HEADER_LEN = ADU_ADDRESS_LEN + ADU_FUNCTION_LEN + ADU_BYTE_COUNT_LEN;
  static constexpr size_t READ_RESPONSE_BYTE_COUNT_OFFSET = ADU_ADDRESS_LEN + ADU_FUNCTION_LEN;
  static constexpr size_t WRITE_REQUEST_HEADER_LEN = ADU_ADDRESS_LEN + ADU_FUNCTION_LEN + ADU_REGISTER_FIELD_LEN +
                                                      ADU_REGISTER_FIELD_LEN + ADU_BYTE_COUNT_LEN;
  static constexpr size_t WRITE_REQUEST_BYTE_COUNT_OFFSET =
      ADU_ADDRESS_LEN + ADU_FUNCTION_LEN + ADU_REGISTER_FIELD_LEN + ADU_REGISTER_FIELD_LEN;
  static constexpr size_t MAX_ADU_LEN = 256;
  static constexpr uint32_t STUCK_ADU_TIMEOUT_US = 100000;
  static constexpr int RX_PRESSURE_BYTES = 128;
  // The three below take the bytes from a possible message start onwards.
  static bool looks_like_adu_start_(const uint8_t *data, size_t len);
  // Length the message should have, or 0 while there are too few bytes to say.
  static size_t expected_adu_length_(const uint8_t *data, size_t len);
  static bool holds_whole_adu_(const uint8_t *data, size_t len);
  // One received byte: append it to the ADU being assembled and log/decode
  // every ADU that completes. Everything after the UART goes through here,
  // which is also where tests/harness.cpp feeds captured bytes in.
  void process_byte_(uint8_t byte, uint32_t now_us);
  void try_complete_adus_();
  void drop_front_(size_t count);
  // Everything that depends on time passing rather than on a byte arriving.
  // `idle` is whether no byte came in since the last call.
  void check_timeouts_(uint32_t now_us, bool idle);
  // The message at the front has stopped coming in: drop it, up to the first
  // whole message behind it (the front bytes can be damage that merely looks
  // like the start of a longer one), and decode what follows.
  void discard_stalled_adu_();
  // Bytes that could not be framed as a function 0x03/0x10 message for slave
  // 1 - another function code, an exception response, another address, or
  // line noise. They are logged rather than dropped silently, because a
  // power-up handshake or a fault report would look exactly like this.
  void discard_front_byte_();
  void flush_unframed_();
  std::vector<uint8_t> unframed_;
  static constexpr size_t UNFRAMED_FLUSH_LEN = 96;
  // The registers one message carries.
  struct RegisterBlock {
    uint16_t start;
    size_t count;
    const uint8_t *payload;
    // False when the start was guessed from the count, because the read
    // request this answers was not seen.
    bool certain;
    uint16_t word(size_t i) const { return (uint16_t) ((this->payload[2 * i] << 8) | this->payload[2 * i + 1]); }
  };
  // Handles one CRC-valid message: publish, then log.
  void handle_adu_(const uint8_t *data, size_t len);
  // Fills in `block` and returns true if the message carries registers. A
  // read request does not, but is remembered to place its response.
  bool parse_adu_(const uint8_t *data, size_t len, RegisterBlock *block);
  void publish_block_(const RegisterBlock &block);
  void log_adu_(const uint8_t *data, size_t len, const RegisterBlock *block);
  static std::string format_registers_(const RegisterBlock &block);
  // Whether a line at this level is wanted at all, so its text is only built
  // when something will print it.
  static bool log_wanted_(int level);
  // Start register and count of the most recent read request, used to
  // attribute the following read response (which carries no address).
  uint16_t last_read_start_reg_{0};
  uint16_t last_read_count_{0};
  static float scale_value_(Scale scale, int32_t raw);
  static std::string ramp_state_text_(uint16_t raw);
  static uint16_t crc16_modbus_(const uint8_t *data, size_t len);
  static bool modbus_crc_valid_(const uint8_t *data, size_t len);

  std::string timestamp_();
  static std::string to_hex_(const uint8_t *data, size_t len);
  static std::string find_ascii_(const uint8_t *data, size_t len);

  int rx_pin_{-1};
  uint32_t baud_rate_{19200};

#ifdef USE_ESP32
  void push_rx_byte_(uint8_t b, uint32_t ts_us);
  static void uart_isr_(void *arg);

  // 8 bytes, so the ring takes 16 kB.
  struct RxByte {
    uint32_t ts_us;
    uint8_t byte;
  };
  static constexpr size_t RX_RING_SIZE = 2048;
  RxByte rx_ring_[RX_RING_SIZE];
  std::atomic<uint32_t> rx_head_{0};
  std::atomic<uint32_t> rx_tail_{0};
  std::atomic<uint32_t> rx_overflow_{0};
  uint32_t rx_overflow_last_reported_{0};
  void *uart_isr_handle_{nullptr};

  void setup_uart_();
#endif
  bool pop_byte_(uint8_t *out_byte, uint32_t *out_us);
  uint32_t now_us_();
  int rx_waiting_();

  std::vector<uint8_t> adu_;
  // expected_adu_length_() of adu_, kept until its front changes.
  size_t adu_expected_len_{0};
  uint32_t adu_start_us_{0};
  uint32_t last_byte_us_{0};
  uint32_t prev_adu_end_us_{0};
  bool have_prev_adu_{false};
  uint32_t seq_{0};
  int rx_peak_{0};
  uint32_t rx_pressure_events_{0};

#ifdef USE_TIME
  time::RealTimeClock *time_{nullptr};
#endif

  // The bus repeats every register about once a second; most of them sit
  // still for minutes. A value is published when its raw register bits
  // change, or when heartbeat_us_ has passed since it was last published.
  // Times are bus timestamps (process_byte_'s clock), which wrap every 71
  // minutes - the heartbeat is capped well below that.
  struct RegisterSensor {
    uint16_t register_address;
    Scale scale;
    sensor::Sensor *sensor;
    uint32_t no_value;
    bool published;
    uint32_t last_raw;
    uint32_t last_publish_us;
    uint32_t last_seen_us;
  };
  bool should_publish_(RegisterSensor &rs, uint32_t raw);
  // Unknown to Home Assistant, once; nothing if it already is.
  static void publish_unknown_(RegisterSensor &rs);
  uint32_t heartbeat_us_{60000000};
  std::vector<RegisterSensor> sensors_;

  // Values older than this are withdrawn. Checked once a second, so the
  // timestamps cannot wrap unnoticed.
  void expire_stale_(uint32_t now_us);
  static constexpr uint32_t STALE_CHECK_INTERVAL_US = 1000000;
  uint32_t timeout_us_{30000000};
  uint32_t last_stale_check_us_{0};
  uint32_t last_answer_us_{0};
  bool bus_connected_{false};
  bool bus_connected_published_{false};
  void publish_bus_connected_(bool connected);
  binary_sensor::BinarySensor *bus_connected_sensor_{nullptr};

  // Published on change only, like the text below.
  struct RegisterBinarySensor {
    uint16_t register_address;
    binary_sensor::BinarySensor *sensor;
    bool published;
    bool last;
    uint32_t last_seen_us;
  };
  static void publish_unknown_(RegisterBinarySensor &rb);
  std::vector<RegisterBinarySensor> binary_sensors_;

  // Text is published on change only: the bus repeats every register about
  // once a second, and a state string that has not moved is not news.
  struct RegisterTextSensor {
    uint16_t register_address;
    TextKind kind;
    text_sensor::TextSensor *sensor;
    bool published;
    std::string last;
    uint32_t last_seen_us;
  };
  std::vector<RegisterTextSensor> text_sensors_;
};

}  // namespace arotherm_modbus
}  // namespace esphome
