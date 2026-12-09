#include "MqttBridge.h"
#include "Provisioning.h"

#include <ArduinoJson.h>
#include <ArduinoMqttClient.h>
#include <NetworkClientSecure.h>
#include <WiFi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>
#include <freertos/task.h>

namespace mqttBridge {
namespace {
constexpr uint32_t COMMAND_AGE_MS = 1500;
struct Sample {
  char body[640];
  char id[37];
};
struct Command { uint32_t received; };

SemaphoreHandle_t configLock;
QueueHandle_t samples, onQueue, offQueue, relayQueue;
provisioning::MqttSettings broker;
String deviceId;
uint32_t configVersion;
bool permitted, localTransport;
bool lastNetwork, lastLocal;

bool due(uint32_t now, uint32_t deadline) {
  return static_cast<int32_t>(now - deadline) >= 0;
}

bool publish(MqttClient& mqtt, const String& topic, const String& body, bool retain) {
  return mqtt.beginMessage(topic, static_cast<unsigned long>(body.length()), retain, 1) &&
         mqtt.print(body) == body.length() && mqtt.endMessage();
}

void readCommand(MqttClient& mqtt, const provisioning::MqttSettings& config,
                 const String& prefix, String (&seen)[8], uint8_t& cursor) {
  const int size = mqtt.parseMessage();
  if (size < 1) return;
  if (size > 320 || mqtt.messageRetain() || mqtt.messageDup()) {
    while (mqtt.available()) mqtt.read();
    return;
  }
  const String topic = mqtt.messageTopic();
  String body;
  while (mqtt.available()) body += char(mqtt.read());
  if (body.length() != size) return;
  bool on;
  if (config.legacy && topic == config.commandTopic && (body == "ON" || body == "OFF")) {
    on = body == "ON";
  } else if (topic == prefix + "command") {
    JsonDocument message;
    if (deserializeJson(message, body)) return;
    const String id = message["id"] | "";
    const String cmd = message["command"] | "";
    const int64_t issued = message["issued_at"] | int64_t(0);
    const int64_t now = time(nullptr);
    if (id.length() != 36 || (cmd != "ON" && cmd != "OFF") ||
        now < 1704067200 || issued > now || now - issued > 4) return;
    for (const auto& previous : seen) if (id == previous) return;
    seen[cursor++ % 8] = id;
    on = cmd == "ON";
  } else {
    return;
  }
  Command command{millis()};
  xQueueOverwrite(on ? onQueue : offQueue, &command);
}

void work(void*) {
  NetworkClient tcp;
  NetworkClientSecure tls;
  MqttClient plain(tcp), secure(tls);
  provisioning::MqttSettings config;
  String prefix, key;
  uint32_t revision = UINT32_MAX, retryAt = 0, delayMs = 1000, stateAt = 0;
  bool open = false, local = false, currentRelay = false;
  String seen[8];
  uint8_t cursor = 0;
  Sample inFlight{};
  bool pending = false, legacySent = false;
  for (;;) {
    xSemaphoreTake(configLock, portMAX_DELAY);
    if (revision != configVersion) {
      revision = configVersion;
      config = broker;
      key = deviceId;
      prefix = String("smartfarm/v1/devices/") + key + "/";
      open = permitted && config.enabled;
      local = localTransport;
      xSemaphoreGive(configLock);
      plain.stop();
      secure.stop();
      xQueueReset(samples);
      pending = false;
      xQueueReset(onQueue);
      xQueueReset(offQueue);
      delayMs = 1000;
      retryAt = stateAt = millis();
    } else {
      xSemaphoreGive(configLock);
    }
    MqttClient& mqtt = local ? plain : secure;
    const uint32_t now = millis();
    if (!open || WiFi.status() != WL_CONNECTED) {
      if (mqtt.connected()) mqtt.stop();
    } else if (!mqtt.connected()) {
      if (due(now, retryAt)) {
        retryAt = now + delayMs;
        delayMs = min(delayMs * 2, uint32_t(30000));
        mqtt.setId(key);
        mqtt.setCleanSession(true);
        mqtt.setConnectionTimeout(1800);
        mqtt.setUsernamePassword(config.user, config.password);
        IPAddress address;
        if (local ? provisioning::localAddress(config.host, address) : time(nullptr) >= 1704067200 &&
            config.ca.length() > 0) {
          if (!local) {
            tls.setCACert(config.ca.c_str());
            tls.setHandshakeTimeout(2);
          }
          if (mqtt.connect(local ? address.toString().c_str() : config.host.c_str(), config.port)) {
            if (!mqtt.subscribe(prefix + "command", 1) || (config.legacy && !mqtt.subscribe(config.commandTopic, 1))) {
              mqtt.stop();
            } else {
              delayMs = 1000;
              stateAt = millis();
            }
          }
        }
      }
    } else {
      readCommand(mqtt, config, prefix, seen, cursor);
      if (xQueueReceive(relayQueue, &currentRelay, 0) || due(now, stateAt)) {
        stateAt = now + 3500;
        JsonDocument state;
        state["relay"] = currentRelay ? "ON" : "OFF";
        String payload;
        serializeJson(state, payload);
        publish(mqtt, prefix + "state", payload, false);
        if (config.legacy) publish(mqtt, config.stateTopic, currentRelay ? "ON" : "OFF", true);
      }
      if (!pending) {
        pending = xQueueReceive(samples, &inFlight, 0);
        legacySent = !config.legacy;
      }
      if (pending) {
        if (!legacySent) legacySent = publish(mqtt, config.dataTopic, inFlight.body, false);
        const String payload = String("{\"sample_id\":\"") + inFlight.id + "\",\"measurement\":" + inFlight.body + "}";
        if (publish(mqtt, prefix + "telemetry", payload, false)) pending = false;
      }
    }
    vTaskDelay(pdMS_TO_TICKS(30));
  }
}
}

void begin() {
  configLock = xSemaphoreCreateMutex();
  samples = xQueueCreate(1, sizeof(Sample));
  onQueue = xQueueCreate(1, sizeof(Command));
  offQueue = xQueueCreate(1, sizeof(Command));
  relayQueue = xQueueCreate(1, sizeof(bool));
  if (!configLock || !samples || !onQueue || !offQueue || !relayQueue ||
      xTaskCreate(work, "sf-mqtt", 8192, nullptr, 1, nullptr) != pdPASS) {
    configLock = nullptr;
  }
}

void configure(bool network, bool local) {
  if (!configLock || (network == lastNetwork && local == lastLocal)) return;
  lastNetwork = network;
  lastLocal = local;
  xSemaphoreTake(configLock, portMAX_DELAY);
  broker = provisioning::mqttSettings();
  deviceId = provisioning::identifier();
  permitted = network;
  localTransport = local;
  configVersion++;
  xSemaphoreGive(configLock);
}

void sample(const String& body, const char* id) {
  Sample entry{};
  if (!configLock || !lastNetwork || body.length() >= sizeof(entry.body)) return;
  memcpy(entry.body, body.c_str(), body.length() + 1);
  strlcpy(entry.id, id, sizeof(entry.id));
  xQueueOverwrite(samples, &entry);
}

void relayState(bool on) {
  static bool initialized = false, previous;
  if (configLock && (!initialized || previous != on)) {
    initialized = true;
    previous = on;
    xQueueOverwrite(relayQueue, &on);
  }
}

bool nextCommand(bool& on) {
  if (!configLock || !lastNetwork) return false;
  Command command;
  if (xQueueReceive(offQueue, &command, 0) && millis() - command.received < COMMAND_AGE_MS) {
    xQueueReset(onQueue);
    on = false;
    return true;
  }
  on = true;
  return xQueueReceive(onQueue, &command, 0) && millis() - command.received < COMMAND_AGE_MS;
}
}

