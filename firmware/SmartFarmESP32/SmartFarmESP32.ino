#include <Arduino.h>
#include <ArduinoJson.h>
#include "Provisioning.h"
#include "MqttBridge.h"
#include "Ota.h"
#include <esp_random.h>
#include <Preferences.h>
#include <SensirionI2cSen66.h>
#include <WiFi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <Wire.h>
#include <driver/gpio.h>
#include <ctype.h>
#include <math.h>

constexpr int SDA_PIN = 21;
constexpr int SCL_PIN = 22;
constexpr gpio_num_t RELAY_PIN = GPIO_NUM_26;
constexpr bool RELAY_ACTIVE_LOW = true;
constexpr uint32_t CONTACT_LIMIT_MS = 6500;
portMUX_TYPE relayLock = portMUX_INITIALIZER_UNLOCKED;
bool relayLease = false;
bool mqttOwnsRelay = false;
uint32_t offUntil = 0;
bool offHold = false;
bool safetyRunning = false;
uint32_t leaseStart = 0;

SensirionI2cSen66 sen66;
Preferences storage;
bool storageReady = false;
bool sessionActive = false;
String lastSession;
String lastCommandId;
String pendingAckId;
String pendingAckBody;

enum class SensorPhase { Reset, Settling, Measuring };
SensorPhase sensorPhase = SensorPhase::Reset;
uint32_t sensorDue = 0;
uint32_t heartbeatDue = 0;
uint32_t commandDue = 0;
unsigned int sensorErrors = 0;
bool sensorFault = false;
bool sensorValidated = false;

bool due(uint32_t deadline) {
  return static_cast<int32_t>(millis() - deadline) >= 0;
}

int relayLevel(bool on) {
  return on == RELAY_ACTIVE_LOW ? LOW : HIGH;
}

const char* relayState() {
  return gpio_get_level(RELAY_PIN) == relayLevel(true) ? "ON" : "OFF";
}

void safeRelay() {
  portENTER_CRITICAL(&relayLock);
  relayLease = false;
  mqttOwnsRelay = false;
  gpio_set_level(RELAY_PIN, relayLevel(false));
  portEXIT_CRITICAL(&relayLock);
}

bool leaseValid() {
  portENTER_CRITICAL(&relayLock);
  const bool valid = relayLease && millis() - leaseStart < CONTACT_LIMIT_MS;
  portEXIT_CRITICAL(&relayLock);
  return valid;
}

void contactEstablished() {
  portENTER_CRITICAL(&relayLock);
  if (!mqttOwnsRelay) {
    relayLease = true;
    leaseStart = millis();
  }
  portEXIT_CRITICAL(&relayLock);
}

bool applyRelay(bool on) {
  portENTER_CRITICAL(&relayLock);
  const bool valid = !on || (relayLease && millis() - leaseStart < CONTACT_LIMIT_MS &&
                              (!offHold || due(offUntil)) && !mqttOwnsRelay);
  if (valid) {
    gpio_set_level(RELAY_PIN, relayLevel(on));
    if (!on) {
      mqttOwnsRelay = false;
      offHold = true;
      offUntil = millis() + 1500;
    }
  }
  portEXIT_CRITICAL(&relayLock);
  return valid;
}

void safetyTask(void*) {
  for (;;) {
    if (WiFi.status() != WL_CONNECTED || !leaseValid()) safeRelay();
    vTaskDelay(pdMS_TO_TICKS(25));
  }
}

void dropRest() {
  portENTER_CRITICAL(&relayLock);
  if (!mqttOwnsRelay) {
    relayLease = false;
    gpio_set_level(RELAY_PIN, relayLevel(false));
  }
  portEXIT_CRITICAL(&relayLock);
  if (sessionActive) {
    provisioning::reconnectSession();
    sessionActive = false;
    pendingAckId = pendingAckBody = "";
  }
}

void suspendRelay() {
  safeRelay();
  dropRest();
}

void handleMqttRelay() {
  bool on;
  if (!mqttBridge::nextCommand(on)) return;
  if (!on) {
    applyRelay(false);
    return;
  }
  if (!safetyRunning || !storageReady || !sensorValidated || sensorFault ||
      !provisioning::networkReady() || ota::blocksRelay()) return;
  portENTER_CRITICAL(&relayLock);
  if (!offHold || due(offUntil)) {
    offHold = false;
    if (gpio_get_level(RELAY_PIN) == relayLevel(false) || mqttOwnsRelay) {
      mqttOwnsRelay = true;
      relayLease = true;
      leaseStart = millis();
      gpio_set_level(RELAY_PIN, relayLevel(true));
    }
  }
  portEXIT_CRITICAL(&relayLock);
}

String devicePath() {
  return String("/api/v1/iot/devices/") + provisioning::identifier();
}

void maintainSession() {
  if (!provisioning::ready() || !safetyRunning || !storageReady || sensorFault) {
    if (sensorFault || !provisioning::networkReady()) suspendRelay();
    else dropRest();
    return;
  }
  if (sessionActive && (provisioning::session() != lastSession || !leaseValid())) dropRest();
  if (!due(heartbeatDue)) return;
  heartbeatDue = millis() + (sessionActive ? 3000 : 1800);
  const bool wasActive = sessionActive;
  JsonDocument heartbeat;
  heartbeat["session"] = provisioning::session();
  heartbeat["firmware"] = provisioning::VERSION;
  heartbeat["hardware_model"] = ota::BOARD;
  heartbeat["ota_capacity"] = ota::capacity();
  heartbeat["firmware_build"] = provisioning::BUILD;
  heartbeat["relay"] = relayState();
  String body;
  serializeJson(heartbeat, body);
  if (provisioning::request(devicePath() + "/heartbeat/", &body, nullptr) != 200 ||
      !provisioning::ready() || (wasActive && !leaseValid())) {
    dropRest();
    return;
  }
  contactEstablished();
  sessionActive = true;
  lastSession = provisioning::session();
}

void addMetric(JsonDocument& data, const char* key, float value, float low, float high, const char* unit) {
  if (isfinite(value) && value >= low && value <= high) {
    data[key] = roundf(value * 100.0f) / 100.0f;
    Serial.printf("%s : %.2f %s\n", key, value, unit);
  } else {
    data[key] = nullptr;
    Serial.printf("%s : indisponible\n", key);
  }
}

void logSensorError(int16_t error) {
  char message[96];
  errorToString(error, message, sizeof(message));
  Serial.printf("SEN66 : %s\n", message);
}

void readSensor() {
  if (!due(sensorDue)) return;
  if (sensorPhase == SensorPhase::Reset) {
    const int16_t error = sen66.deviceReset();
    if (error) {
      sensorFault = true;
      suspendRelay();
      logSensorError(error);
      sensorDue = millis() + 10000;
    } else {
      sensorPhase = SensorPhase::Settling;
      // Sensirion's reset call already waits for the sensor to settle.
      sensorDue = millis();
    }
    return;
  }
  if (sensorPhase == SensorPhase::Settling) {
    const int16_t error = sen66.startContinuousMeasurement();
    if (error) {
      sensorFault = true;
      suspendRelay();
      logSensorError(error);
      sensorPhase = SensorPhase::Reset;
      sensorDue = millis() + 10000;
    } else {
      Serial.println("SEN66 démarré");
      sensorPhase = SensorPhase::Measuring;
      sensorErrors = 0;
      sensorDue = millis() + 3000;
    }
    return;
  }

  sensorDue = millis() + 3000;
  float pm1, pm25, pm4, pm10, humidity, temperature, voc, nox;
  uint16_t co2;
  const int16_t error = sen66.readMeasuredValues(pm1, pm25, pm4, pm10, humidity, temperature, voc, nox, co2);
  if (error) {
    sensorFault = true;
    suspendRelay();
    logSensorError(error);
    if (++sensorErrors >= 3) sensorPhase = SensorPhase::Reset;
    return;
  }
  sensorErrors = 0;

  JsonDocument data;
  addMetric(data, "temperature", temperature, -50, 100, "C");
  addMetric(data, "humidity", humidity, 0, 100, "%");
  addMetric(data, "pm1", pm1, 0, 6553.4f, "ug/m3");
  addMetric(data, "pm25", pm25, 0, 6553.4f, "ug/m3");
  addMetric(data, "pm4", pm4, 0, 6553.4f, "ug/m3");
  addMetric(data, "pm10", pm10, 0, 6553.4f, "ug/m3");
  addMetric(data, "voc", voc, 0, 500, "indice");
  addMetric(data, "nox", nox, 0, 500, "indice");
  if (co2 > 0 && co2 < UINT16_MAX) {
    data["co2"] = co2;
    Serial.printf("co2 : %u ppm\n", co2);
  } else {
    data["co2"] = nullptr;
    Serial.println("co2 : indisponible");
  }

  bool hasReading = false;
  for (JsonPair pair : data.as<JsonObject>()) hasReading |= !pair.value().isNull();
  sensorFault = !hasReading;
  if (sensorFault) suspendRelay();
  sensorValidated = hasReading;
  if (!hasReading || !provisioning::networkReady()) return;
  data["device_id"] = provisioning::identifier();
  data["relay"] = relayState();
  String body;
  serializeJson(data, body);
  uint8_t bytes[16];
  esp_fill_random(bytes, sizeof(bytes));
  char sampleId[37];
  snprintf(sampleId, sizeof(sampleId), "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
      bytes[0], bytes[1], bytes[2], bytes[3], bytes[4], bytes[5], bytes[6], bytes[7],
      bytes[8], bytes[9], bytes[10], bytes[11], bytes[12], bytes[13], bytes[14], bytes[15]);
  mqttBridge::sample(body, sampleId);
  if (!sessionActive || !provisioning::ready()) return;
  const int status = provisioning::request("/api/v1/iot/measurements/", &body, nullptr, sampleId);
  if (status <= 0 || status == 401 || status == 403 || status >= 500) dropRest();
  if (status == 201) {
    Serial.println("Relevé enregistré par SmartFarm");
  }
}

void pollRelay() {
  if (!sessionActive || !leaseValid() || !provisioning::ready() || !due(commandDue)) return;
  commandDue = millis() + 1500;
  const String path = devicePath() + "/commands/";
  if (pendingAckId.length()) {
    const int code = provisioning::request(path + pendingAckId + "/ack/", &pendingAckBody, nullptr);
    if (code == 200 || code == 404 || code == 409) {
      if (code == 200) Serial.println("Accusé reçu par SmartFarm");
      pendingAckId = "";
      pendingAckBody = "";
    } else {
      dropRest();
    }
    return;
  }

  const uint32_t started = millis();
  String reply;
  if (provisioning::request(path + "next/?relay=" + relayState(), nullptr, &reply) != 200 ||
      !provisioning::ready() || !leaseValid()) {
    dropRest();
    return;
  }
  JsonDocument response;
  if (deserializeJson(response, reply) || !response.is<JsonObject>()) {
    dropRest();
    return;
  }
  JsonObjectConst command = response["command"].as<JsonObjectConst>();
  if (command.isNull()) return;

  const char* id = command["id"] | "";
  const char* value = command["command"] | "";
  if (strlen(id) != 36) return;
  for (size_t i = 0; i < 36; ++i) {
    const bool separator = i == 8 || i == 13 || i == 18 || i == 23;
    if (separator ? id[i] != '-' : !isxdigit(static_cast<unsigned char>(id[i]))) return;
  }
  const bool valid = strcmp(value, "ON") == 0 || strcmp(value, "OFF") == 0;
  const uint32_t remaining = command["remaining_ms"] | 0U;
  if (!valid || remaining <= millis() - started) return;

  bool accepted = lastCommandId == id;
  if (!accepted && storageReady && storage.putString("last-id", id) == strlen(id)) {
    // A retry or reboot cannot reapply a command already accepted.
    lastCommandId = id;
    accepted = provisioning::ready() && applyRelay(strcmp(value, "ON") == 0);
    if (!accepted) dropRest();
  }
  const char* actual = relayState();
  JsonDocument ack;
  ack["relay"] = actual;
  ack["success"] = accepted && strcmp(actual, value) == 0;
  pendingAckId = id;
  serializeJson(ack, pendingAckBody);
  Serial.printf("Commande %s : GPIO26 %s\n", id, actual);
  commandDue = millis();
}

void setup() {
  gpio_set_level(RELAY_PIN, relayLevel(false));
  gpio_set_direction(RELAY_PIN, GPIO_MODE_INPUT_OUTPUT);
  Serial.begin(115200);
  Serial.println("SmartFarm · relais OFF");
  storageReady = storage.begin("sf-relay", false);
  if (storageReady) lastCommandId = storage.getString("last-id", "");
  else Serial.println("Mémoire des commandes indisponible");
  Wire.begin(SDA_PIN, SCL_PIN, 100000);
  Wire.setTimeOut(50);
  sen66.begin(Wire, SEN66_I2C_ADDR_6B);
  provisioning::begin(suspendRelay);
  ota::begin(safeRelay);
  mqttBridge::begin();
  safetyRunning = xTaskCreate(safetyTask, "relay-safety", 2048, nullptr, 3, nullptr) == pdPASS;
  if (!safetyRunning) Serial.println("Surveillance relais indisponible");
}

void loop() {
  provisioning::tick();
  mqttBridge::configure(provisioning::networkReady(), provisioning::localMode());
  handleMqttRelay();
  maintainSession();
  if (!ota::blocksRelay()) pollRelay();
  readSensor();
  mqttBridge::relayState(!strcmp(relayState(), "ON"));
  ota::tick(sessionActive && safetyRunning && storageReady, sensorValidated && !sensorFault);
#ifdef SMARTFARM_STATUS_LED_PIN
  static bool initialized = false;
  if (!initialized) {
    pinMode(SMARTFARM_STATUS_LED_PIN, OUTPUT);
    initialized = true;
  }
  const bool on = provisioning::configuring() ? millis() % 400 < 200
                : sessionActive ? true
                : WiFi.status() == WL_CONNECTED ? millis() % 2000 < 200
                : millis() % 1000 < 500;
  digitalWrite(SMARTFARM_STATUS_LED_PIN, on ? HIGH : LOW);
#endif
  delay(2);
}
