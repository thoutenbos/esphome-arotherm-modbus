#include "arotherm_modbus.h"
#include "esphome/core/log.h"
#include "esphome/core/hal.h"
#include "esphome/core/version.h"
#ifdef USE_LOGGER
#include "esphome/components/logger/logger.h"
#endif

#include <cmath>
#include <cstdio>
#include <cstring>

#ifdef USE_ESP32
#include "driver/uart.h"
#include "hal/uart_ll.h"
#include "hal/uart_hal.h"
#include "esp_timer.h"
#include "esp_intr_alloc.h"
// uart_periph_signal[] moved from soc/ to hal/ in ESP-IDF 6.0 (esp_hal_uart);
// the struct and its .irq field are unchanged.
#if __has_include("hal/uart_periph.h")
#include "hal/uart_periph.h"
#else
#include "soc/uart_periph.h"
#endif
#include "esp_attr.h"
#endif

namespace esphome {
namespace arotherm_modbus {

static const char *const TAG = "arotherm_modbus";

#ifdef USE_ESP32
static constexpr uart_port_t MODBUS_UART_NUM = UART_NUM_2;

void IRAM_ATTR AroThermModbus::uart_isr_(void *arg) {
  auto *self = static_cast<AroThermModbus *>(arg);
  uart_dev_t *hw = UART_LL_GET_HW(MODBUS_UART_NUM);
  uart_hal_context_t hal{};
  hal.dev = hw;
  while (uart_hal_get_rxfifo_len(&hal) > 0) {
    uint8_t b;
    int rd_len = 1;
    uart_hal_read_rxfifo(&hal, &b, &rd_len);
    self->push_rx_byte_(b, (uint32_t) esp_timer_get_time());
  }
  uart_ll_clr_intsts_mask(hw, uart_ll_get_intsts_mask(hw));
}

void IRAM_ATTR AroThermModbus::push_rx_byte_(uint8_t b, uint32_t ts_us) {
  const uint32_t head = this->rx_head_.load(std::memory_order_relaxed);
  const uint32_t next = (head + 1) & (RX_RING_SIZE - 1);
  if (next == this->rx_tail_.load(std::memory_order_acquire)) {
    this->rx_overflow_.fetch_add(1, std::memory_order_relaxed);
    return;
  }
  this->rx_ring_[head].byte = b;
  this->rx_ring_[head].ts_us = ts_us;
  this->rx_head_.store(next, std::memory_order_release);
}
#endif  // USE_ESP32

std::string AroThermModbus::to_hex_(const uint8_t *data, size_t len) {
  static const char *hex_chars = "0123456789ABCDEF";
  std::string out;
  out.reserve(len * 3);
  for (size_t i = 0; i < len; i++) {
    if (i > 0)
      out += ' ';
    out += hex_chars[(data[i] >> 4) & 0x0F];
    out += hex_chars[data[i] & 0x0F];
  }
  return out;
}

std::string AroThermModbus::find_ascii_(const uint8_t *data, size_t len) {
  static constexpr size_t MIN_RUN = 4;
  std::string out;
  size_t i = 0;
  while (i < len) {
    size_t start = i;
    while (i < len && data[i] >= 0x20 && data[i] <= 0x7E)
      i++;
    if (i - start >= MIN_RUN) {
      if (!out.empty())
        out += ", ";
      out += '"';
      out.append(reinterpret_cast<const char *>(data + start), i - start);
      out += '"';
    } else if (i == start) {
      i++;
    }
  }
  return out;
}

bool AroThermModbus::log_wanted_(int level) {
  if (level > ESPHOME_LOG_LEVEL)
    return false;  // compiled out
#ifdef USE_LOGGER
#if ESPHOME_VERSION_CODE >= VERSION_CODE(2026, 11, 0)
  return logger::global_logger != nullptr && level <= (int) logger::global_logger->get_log_level(TAG);
#else
  return true;  // no way to ask for the level a tag is set to at run time
#endif
#else
  return false;
#endif
}

std::string AroThermModbus::timestamp_() {
#ifdef USE_TIME
  if (this->time_ == nullptr)
    return "??";
  auto t = this->time_->now();
  if (!t.is_valid())
    return "??";
  char buf[24];
  snprintf(buf, sizeof(buf), "%04d-%02d-%02d %02d:%02d:%02d", t.year, t.month, t.day_of_month, t.hour, t.minute,
            t.second);
  return buf;
#else
  return "??";
#endif
}

void AroThermModbus::setup() {
  this->adu_.reserve(MAX_ADU_LEN);
#ifdef USE_ESP32
  this->setup_uart_();
#else
  ESP_LOGE(TAG, "arotherm_modbus requires ESP32 - this build target doesn't have the raw UART FIFO "
                "access it needs");
  this->mark_failed();
#endif
}

#ifdef USE_ESP32
void AroThermModbus::setup_uart_() {
  if (this->rx_pin_ < 0) {
    ESP_LOGE(TAG, "rx_pin is not set - cannot start");
    this->mark_failed();
    return;
  }

  uart_config_t cfg = {};
  cfg.baud_rate = (int) this->baud_rate_;
  cfg.data_bits = UART_DATA_8_BITS;
  cfg.parity = UART_PARITY_DISABLE;
  cfg.stop_bits = UART_STOP_BITS_1;
  cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
  cfg.source_clk = UART_SCLK_DEFAULT;
  esp_err_t err = uart_param_config(MODBUS_UART_NUM, &cfg);
  if (err != ESP_OK) {
    ESP_LOGE(TAG, "uart_param_config failed (%d)", (int) err);
    this->mark_failed();
    return;
  }

  err = uart_set_pin(MODBUS_UART_NUM, UART_PIN_NO_CHANGE, this->rx_pin_, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
  if (err != ESP_OK) {
    ESP_LOGE(TAG, "uart_set_pin(rx=%d) failed (%d)", this->rx_pin_, (int) err);
    this->mark_failed();
    return;
  }

  err = esp_intr_alloc(uart_periph_signal[MODBUS_UART_NUM].irq, 0, &AroThermModbus::uart_isr_, this,
                        reinterpret_cast<intr_handle_t *>(&this->uart_isr_handle_));
  if (err != ESP_OK) {
    ESP_LOGE(TAG, "esp_intr_alloc failed (%d)", (int) err);
    this->mark_failed();
    return;
  }

  uart_intr_config_t intr_conf = {};
  intr_conf.intr_enable_mask = UART_INTR_RXFIFO_FULL;
  intr_conf.rxfifo_full_thresh = 1;
  intr_conf.rx_timeout_thresh = 0;
  intr_conf.txfifo_empty_intr_thresh = 0;
  err = uart_intr_config(MODBUS_UART_NUM, &intr_conf);
  if (err != ESP_OK) {
    ESP_LOGE(TAG, "uart_intr_config failed (%d)", (int) err);
    this->mark_failed();
    return;
  }
}
#endif  // USE_ESP32

void AroThermModbus::dump_config() {
  ESP_LOGCONFIG(TAG, "aroTHERM Modbus:");
#ifdef USE_ESP32
  ESP_LOGCONFIG(TAG, "  Receiving on UART%d, GPIO%d, %u baud", (int) MODBUS_UART_NUM, this->rx_pin_,
                (unsigned) this->baud_rate_);
#endif
  if (this->heartbeat_us_ == 0) {
    ESP_LOGCONFIG(TAG, "  Heartbeat: every poll is published");
  } else {
    ESP_LOGCONFIG(TAG, "  Heartbeat: %u s", (unsigned) (this->heartbeat_us_ / 1000000));
  }
  if (this->timeout_us_ == 0) {
    ESP_LOGCONFIG(TAG, "  Timeout: none, the last value is kept");
  } else {
    ESP_LOGCONFIG(TAG, "  Timeout: %u s", (unsigned) (this->timeout_us_ / 1000000));
  }
  ESP_LOGCONFIG(TAG, "  Sensors: %u numeric, %u binary, %u text", (unsigned) this->sensors_.size(),
                (unsigned) this->binary_sensors_.size(), (unsigned) this->text_sensors_.size());
  if (this->is_failed())
    ESP_LOGE(TAG, "  Setup failed: nothing is received");
}

bool AroThermModbus::pop_byte_(uint8_t *out_byte, uint32_t *out_us) {
#ifdef USE_ESP32
  const uint32_t tail = this->rx_tail_.load(std::memory_order_relaxed);
  const uint32_t head = this->rx_head_.load(std::memory_order_acquire);
  if (tail == head)
    return false;
  *out_byte = this->rx_ring_[tail].byte;
  *out_us = this->rx_ring_[tail].ts_us;
  this->rx_tail_.store((tail + 1) & (RX_RING_SIZE - 1), std::memory_order_release);
  return true;
#else
  (void) out_byte;
  (void) out_us;
  return false;
#endif
}

uint32_t AroThermModbus::now_us_() {
#ifdef USE_ESP32
  return (uint32_t) esp_timer_get_time();
#else
  return 0;
#endif
}

int AroThermModbus::rx_waiting_() {
#ifdef USE_ESP32
  const uint32_t head = this->rx_head_.load(std::memory_order_acquire);
  const uint32_t tail = this->rx_tail_.load(std::memory_order_relaxed);
  return (int) ((head - tail) & (RX_RING_SIZE - 1));
#else
  return 0;
#endif
}

void AroThermModbus::loop() {
  if (this->is_failed())
    return;
#ifdef USE_ESP32
  const uint32_t ovf = this->rx_overflow_.load(std::memory_order_relaxed);
  if (ovf != this->rx_overflow_last_reported_) {
    ESP_LOGW(TAG, "receive ring buffer overflow: %u byte(s) dropped since boot - this capture is no "
                  "longer reliable from that point; the ring may need to be larger, or loop() is being "
                  "starved by something else",
             (unsigned) ovf);
    this->rx_overflow_last_reported_ = ovf;
  }
#endif

  int waiting = this->rx_waiting_();
  if (waiting > this->rx_peak_)
    this->rx_peak_ = waiting;
  if (waiting >= RX_PRESSURE_BYTES) {
    this->rx_pressure_events_++;
    ESP_LOGW(TAG, "receive backlog %d bytes (peak %d, %u times) - messages may be at "
                  "risk of loss; treat traces from this run with suspicion",
             waiting, this->rx_peak_, (unsigned) this->rx_pressure_events_);
  }

  bool got_byte = false;
  uint8_t byte;
  uint32_t now;
  while (this->pop_byte_(&byte, &now)) {
    got_byte = true;
    this->process_byte_(byte, now);
  }

  this->check_timeouts_(this->now_us_(), !got_byte);
}

void AroThermModbus::check_timeouts_(uint32_t now_us, bool idle) {
  if (idle && now_us - this->last_byte_us_ > STUCK_ADU_TIMEOUT_US) {
    while (!this->adu_.empty())
      this->discard_stalled_adu_();
    // Report what was discarded now, so its timestamp is the moment it
    // happened and not that of the next message.
    this->flush_unframed_();
  }
  if (now_us - this->last_stale_check_us_ >= STALE_CHECK_INTERVAL_US) {
    this->last_stale_check_us_ = now_us;
    this->expire_stale_(now_us);
  }
}

void AroThermModbus::discard_stalled_adu_() {
  size_t drop = 1;
  while (drop < this->adu_.size() && !holds_whole_adu_(this->adu_.data() + drop, this->adu_.size() - drop))
    drop++;
  // A lone 0x00 between messages is the line settling as the bus turns
  // around - several per poll on some adapters, carrying nothing. Only
  // VERBOSE shows it; anything longer is a real fragment and stays a warning.
  if (this->adu_.size() == 1 && this->adu_[0] == 0x00) {
    ESP_LOGV(TAG, "[%s] lone 0x00 discarded after %ums idle", this->timestamp_().c_str(),
             (unsigned) (STUCK_ADU_TIMEOUT_US / 1000));
  } else {
    ESP_LOGW(TAG, "[%s] incomplete message discarded after %ums idle: [%s]", this->timestamp_().c_str(),
             (unsigned) (STUCK_ADU_TIMEOUT_US / 1000), to_hex_(this->adu_.data(), drop).c_str());
  }
  this->drop_front_(drop);
  this->try_complete_adus_();
}

void AroThermModbus::expire_stale_(uint32_t now_us) {
  if (this->timeout_us_ == 0)
    return;
  for (auto &rs : this->sensors_) {
    if (rs.published && now_us - rs.last_seen_us > this->timeout_us_)
      publish_unknown_(rs);
  }
  for (auto &rb : this->binary_sensors_) {
    if (rb.published && now_us - rb.last_seen_us > this->timeout_us_)
      publish_unknown_(rb);
  }
  for (auto &ts : this->text_sensors_) {
    // The serial number and firmware version stay true with the bus down.
    if (ts.kind != TextKind::COMPRESSOR_RAMP_STATE)
      continue;
    if (ts.published && now_us - ts.last_seen_us > this->timeout_us_) {
      ts.published = false;
      ts.sensor->publish_state("unknown");  // Home Assistant's own word for it
    }
  }
  // Also reached without ever having had an answer, a timeout after boot.
  if ((this->bus_connected_ || !this->bus_connected_published_) &&
      now_us - this->last_answer_us_ > this->timeout_us_)
    this->publish_bus_connected_(false);
}

void AroThermModbus::publish_bus_connected_(bool connected) {
  if (this->bus_connected_published_ && this->bus_connected_ == connected)
    return;
  this->bus_connected_published_ = true;
  this->bus_connected_ = connected;
  if (this->bus_connected_sensor_ != nullptr)
    this->bus_connected_sensor_->publish_state(connected);
}

void AroThermModbus::process_byte_(uint8_t byte, uint32_t now_us) {
  if (this->adu_.empty())
    this->adu_start_us_ = now_us;
  this->adu_.push_back(byte);
  this->last_byte_us_ = now_us;
  this->try_complete_adus_();
}

bool AroThermModbus::looks_like_adu_start_(const uint8_t *data, size_t len) {
  if (len < ADU_ADDRESS_LEN + ADU_FUNCTION_LEN)
    return false;
  if (data[0] != SLAVE_ADDRESS)
    return false;
  return data[1] == FUNCTION_READ_HOLDING_REGISTERS || data[1] == FUNCTION_WRITE_MULTIPLE_REGISTERS;
}

size_t AroThermModbus::expected_adu_length_(const uint8_t *data, size_t len) {
  if (len < FIXED_ADU_LEN)
    return 0;
  if (modbus_crc_valid_(data, FIXED_ADU_LEN))
    return FIXED_ADU_LEN;
  const bool is_read = data[1] == FUNCTION_READ_HOLDING_REGISTERS;
  const size_t byte_count_offset = is_read ? READ_RESPONSE_BYTE_COUNT_OFFSET : WRITE_REQUEST_BYTE_COUNT_OFFSET;
  const size_t header_len = is_read ? READ_RESPONSE_HEADER_LEN : WRITE_REQUEST_HEADER_LEN;
  return header_len + data[byte_count_offset] + ADU_CRC_LEN;
}

bool AroThermModbus::holds_whole_adu_(const uint8_t *data, size_t len) {
  if (!looks_like_adu_start_(data, len))
    return false;
  const size_t want = expected_adu_length_(data, len);
  return want != 0 && want <= MAX_ADU_LEN && want <= len && modbus_crc_valid_(data, want);
}

void AroThermModbus::try_complete_adus_() {
  while (true) {
    if (this->adu_.size() < ADU_ADDRESS_LEN + ADU_FUNCTION_LEN)
      return;  // wait for address + function
    if (!looks_like_adu_start_(this->adu_.data(), this->adu_.size())) {
      this->discard_front_byte_();
      continue;
    }
    if (this->adu_expected_len_ == 0)
      this->adu_expected_len_ = expected_adu_length_(this->adu_.data(), this->adu_.size());
    const size_t want = this->adu_expected_len_;
    if (want == 0)
      return;
    if (want > MAX_ADU_LEN) {
      this->discard_front_byte_();
      continue;
    }
    if (this->adu_.size() < want)
      return;
    if (modbus_crc_valid_(this->adu_.data(), want)) {
      this->flush_unframed_();
      this->handle_adu_(this->adu_.data(), want);
      this->drop_front_(want);
      this->prev_adu_end_us_ = this->last_byte_us_;
      this->have_prev_adu_ = true;
      continue;
    }
    this->discard_front_byte_();
  }
}

void AroThermModbus::drop_front_(size_t count) {
  this->adu_.erase(this->adu_.begin(), this->adu_.begin() + count);
  this->adu_expected_len_ = 0;
}

void AroThermModbus::discard_front_byte_() {
  this->unframed_.push_back(this->adu_.front());
  this->drop_front_(1);
  if (this->unframed_.size() >= UNFRAMED_FLUSH_LEN)
    this->flush_unframed_();
}

void AroThermModbus::flush_unframed_() {
  if (this->unframed_.empty())
    return;
  if (log_wanted_(ESPHOME_LOG_LEVEL_DEBUG)) {
    ESP_LOGD(TAG, "[%s] UNFRAMED bytes=%u [%s]", this->timestamp_().c_str(), (unsigned) this->unframed_.size(),
             to_hex_(this->unframed_.data(), this->unframed_.size()).c_str());
  }
  this->unframed_.clear();
}

void AroThermModbus::handle_adu_(const uint8_t *data, size_t len) {
  this->seq_++;
  RegisterBlock block;
  const bool has_block = this->parse_adu_(data, len, &block);
  if (has_block)
    this->publish_block_(block);
  if (log_wanted_(ESPHOME_LOG_LEVEL_DEBUG))
    this->log_adu_(data, len, has_block ? &block : nullptr);
}

void AroThermModbus::log_adu_(const uint8_t *data, size_t len, const RegisterBlock *block) {
  std::string gap = this->have_prev_adu_
                         ? std::to_string(this->adu_start_us_ - this->prev_adu_end_us_) + "us"
                         : "n/a (first message seen)";
  std::string ascii = find_ascii_(data, len);
  std::string ascii_suffix = ascii.empty() ? "" : " ascii=[" + ascii + "]";
  // The registers spelled out take up twice as much as the message itself, so
  // they are only added at VERBOSE - and only when it is certain which
  // registers they are.
  std::string regs_suffix;
  if (block != nullptr && block->certain && block->count > 0 && log_wanted_(ESPHOME_LOG_LEVEL_VERBOSE))
    regs_suffix = " regs=[" + format_registers_(*block) + "]";
  ESP_LOGD(TAG, "[%s] #%u gap=%s len=%u [%s]%s%s", this->timestamp_().c_str(), (unsigned) this->seq_, gap.c_str(),
           (unsigned) len, to_hex_(data, len).c_str(), ascii_suffix.c_str(), regs_suffix.c_str());
}

std::string AroThermModbus::format_registers_(const RegisterBlock &block) {
  std::string out;
  out.reserve(block.count * 17);
  char buf[24];
  for (size_t i = 0; i < block.count; i++) {
    const uint16_t raw = block.word(i);
    snprintf(buf, sizeof(buf), "%s%04X=%04X(%.2f)", i ? " " : "", (unsigned) (block.start + i), raw,
              (int16_t) raw / 16.0f);
    out += buf;
  }
  return out;
}

uint16_t AroThermModbus::crc16_modbus_(const uint8_t *data, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (int b = 0; b < 8; b++) {
      if (crc & 1) {
        crc = (uint16_t) ((crc >> 1) ^ 0xA001);
      } else {
        crc = (uint16_t) (crc >> 1);
      }
    }
  }
  return crc;
}

bool AroThermModbus::modbus_crc_valid_(const uint8_t *data, size_t len) {
  if (len < 4)
    return false;
  uint16_t crc = crc16_modbus_(data, len - 2);
  return data[len - 2] == (crc & 0xFF) && data[len - 1] == ((crc >> 8) & 0xFF);
}

float AroThermModbus::scale_value_(Scale scale, int32_t raw) {
  switch (scale) {
    case Scale::DIV10:
      return raw / 10.0f;
    case Scale::DIV50:
      return raw / 50.0f;
    case Scale::DIV100:
      return raw / 100.0f;
    case Scale::DIV1000:
      return raw / 1000.0f;
    case Scale::D2C:
      return raw / 16.0f;
    case Scale::RAW:
    case Scale::URAW:
    default:
      return (float) raw;
  }
}

bool AroThermModbus::should_publish_(RegisterSensor &rs, uint32_t raw) {
  const uint32_t now = this->last_byte_us_;
  if (rs.published && raw == rs.last_raw && this->heartbeat_us_ != 0 &&
      now - rs.last_publish_us < this->heartbeat_us_)
    return false;
  rs.published = true;
  rs.last_raw = raw;
  rs.last_publish_us = now;
  return true;
}

void AroThermModbus::publish_unknown_(RegisterSensor &rs) {
  if (!rs.published)
    return;
  rs.published = false;
  rs.sensor->publish_state(NAN);
}

void AroThermModbus::publish_unknown_(RegisterBinarySensor &rb) {
  if (!rb.published)
    return;
  rb.published = false;
  rb.sensor->invalidate_state();
}

void AroThermModbus::publish_block_(const RegisterBlock &block) {
  for (auto &rs : this->sensors_) {
    if (rs.register_address < block.start || rs.register_address >= block.start + block.count)
      continue;
    const size_t offset = rs.register_address - block.start;
    if (rs.scale == Scale::F32) {
      // Needs this register and the next, so it must not run off the block.
      if (offset + 1 >= block.count)
        continue;
      const uint32_t bits = ((uint32_t) block.word(offset) << 16) | block.word(offset + 1);
      float value;
      memcpy(&value, &bits, sizeof(value));
      rs.last_seen_us = this->last_byte_us_;
      if (!std::isfinite(value)) {
        publish_unknown_(rs);
      } else if (this->should_publish_(rs, bits)) {
        rs.sensor->publish_state(value);
      }
      continue;
    }
    const uint16_t word = block.word(offset);
    rs.last_seen_us = this->last_byte_us_;
    // "No sensor fitted", or one that has failed: unknown, instead of the
    // sentinel scaled into range. 0x8000 on a temperature is -2048 C and is
    // always this; other scales name their own word, because 0xFFFF can be a
    // legitimate state elsewhere.
    if (word == rs.no_value || (rs.scale == Scale::D2C && word == 0x8000)) {
      publish_unknown_(rs);
      continue;
    }
    if (!this->should_publish_(rs, word))
      continue;
    const int32_t raw = rs.scale == Scale::URAW ? (int32_t) word : (int32_t) (int16_t) word;
    rs.sensor->publish_state(scale_value_(rs.scale, raw));
  }

  for (auto &rb : this->binary_sensors_) {
    if (rb.register_address < block.start || rb.register_address >= block.start + block.count)
      continue;
    const uint16_t word = block.word(rb.register_address - block.start);
    rb.last_seen_us = this->last_byte_us_;
    if (word > 1) {
      publish_unknown_(rb);
      continue;
    }
    const bool on = word == 1;
    if (rb.published && on == rb.last)
      continue;
    rb.published = true;
    rb.last = on;
    rb.sensor->publish_state(on);
  }

  for (auto &ts : this->text_sensors_) {
    if (ts.register_address < block.start || ts.register_address >= block.start + block.count)
      continue;
    const size_t offset = ts.register_address - block.start;
    auto reg = [&](size_t i) -> uint16_t { return block.word(offset + i); };
    ts.last_seen_us = this->last_byte_us_;
    std::string text;
    if (ts.kind == TextKind::FIRMWARE_VERSION) {
      // Needs this register and the next two.
      if (offset + 2 >= block.count)
        continue;
      char buf[24];
      snprintf(buf, sizeof(buf), "%u.%u.%u", (unsigned) reg(0), (unsigned) reg(1), (unsigned) reg(2));
      text = buf;
    } else if (ts.kind == TextKind::SERIAL_NUMBER) {
      static constexpr size_t SERIAL_REGISTERS = 18;
      if (offset + SERIAL_REGISTERS > block.count)
        continue;
      for (size_t i = 0; i < SERIAL_REGISTERS; i++) {
        const uint16_t word = reg(i);
        // The first register carries one character, in its low byte.
        const char pair[2] = {(char) (word >> 8), (char) (word & 0xFF)};
        for (size_t b = (i == 0 ? 1 : 0); b < 2; b++) {
          if (pair[b] >= 0x21 && pair[b] <= 0x7E && pair[b] != '<')
            text += pair[b];
        }
      }
      if (text.empty())
        continue;
    } else {
      text = ramp_state_text_(reg(0));
    }
    if (ts.published && text == ts.last)
      continue;
    ts.published = true;
    ts.last = text;
    ts.sensor->publish_state(text);
  }
}

// 0x214E: bit 0 = drive on, then one of bit 2 (at speed), bit 3 (ramping up),
// bit 4 (ramping down). Only 0, 1, 5, 9, 16 and 17 have been seen on the bus;
// anything else is spelled out bit by bit rather than guessed at.
std::string AroThermModbus::ramp_state_text_(uint16_t raw) {
  switch (raw) {
    case 0:
      return "Off";
    case 1:
      return "Starting";
    case 5:
      return "At speed";
    case 9:
      return "Ramping up";
    case 17:
      return "Ramping down";
    case 16:
      return "Ramping down to stop";
    default:
      break;
  }
  static const char *const BIT_NAMES[] = {"drive on", "bit 1", "at speed", "ramping up", "ramping down"};
  std::string text;
  for (int bit = 0; bit < 16; bit++) {
    if (!(raw & (1u << bit)))
      continue;
    if (!text.empty())
      text += ", ";
    if (bit < 5) {
      text += BIT_NAMES[bit];
    } else {
      char buf[12];
      snprintf(buf, sizeof(buf), "bit %d", bit);
      text += buf;
    }
  }
  return text;
}

bool AroThermModbus::parse_adu_(const uint8_t *data, size_t len, RegisterBlock *block) {
  const uint16_t start = (uint16_t) ((data[2] << 8) | data[3]);
  const uint16_t count = (uint16_t) ((data[4] << 8) | data[5]);

  if (data[1] == FUNCTION_WRITE_MULTIPLE_REGISTERS) {
    if (len == FIXED_ADU_LEN)
      return false;  // the acknowledgement
    const uint8_t byte_count = data[WRITE_REQUEST_BYTE_COUNT_OFFSET];
    if (byte_count != count * 2 || WRITE_REQUEST_HEADER_LEN + byte_count + ADU_CRC_LEN != len)
      return false;
    *block = {start, count, data + WRITE_REQUEST_HEADER_LEN, true};
    return true;
  }

  // A read request names the block its response belongs to; the response
  // itself carries no start address. Remember it for the next response.
  if (len == FIXED_ADU_LEN) {
    this->last_read_start_reg_ = start;
    this->last_read_count_ = count;
    return false;
  }

  const uint8_t byte_count = data[READ_RESPONSE_BYTE_COUNT_OFFSET];
  if (byte_count % 2 != 0 || READ_RESPONSE_HEADER_LEN + byte_count + ADU_CRC_LEN != len)
    return false;
  this->last_answer_us_ = this->last_byte_us_;
  this->publish_bus_connected_(true);
  const size_t n_regs = byte_count / 2;

  uint16_t base_register;
  bool certain = false;
  if (n_regs == this->last_read_count_ && this->last_read_start_reg_ != 0) {
    // Normal case: the response to the read request seen just before it.
    // This also covers units whose blocks have other lengths than the
    // VWZ AI / aroTHERM 75/8.1: an aroTHERM Split plus (outdoor unit
    // VWL 75/8.2, indoor unit VWL 77/8.2 IS) reads 32 registers from
    // 0x2000 instead of 34.
    base_register = this->last_read_start_reg_;
    certain = true;
  } else if (n_regs == 34) {  // fallback: no matching request seen yet
    base_register = 0x2000;
  } else if (n_regs == 32) {  // the same block on an aroTHERM Split plus
    base_register = 0x2000;
  } else if (n_regs == 98) {
    base_register = 0x2100;
  } else if (n_regs == 73) {
    base_register = 0x2200;
  } else {
    return false;
  }
  *block = {base_register, n_regs, data + READ_RESPONSE_HEADER_LEN, certain};
  return true;
}

}  // namespace arotherm_modbus
}  // namespace esphome
