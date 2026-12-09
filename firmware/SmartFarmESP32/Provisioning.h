#pragma once
#include <Arduino.h>
#include <ArduinoJson.h>
#include <IPAddress.h>

namespace provisioning {
struct MqttSettings {
  bool enabled = false, legacy = false;
  uint16_t port = 8883;
  String host, user, password, ca;
  String dataTopic = "air/qualite/mesures";
  String stateTopic = "air/qualite/relais/etat";
  String commandTopic = "air/qualite/relais/commande";
};
const MqttSettings& mqttSettings();
bool localMode();
bool localAddress(const String& host, IPAddress& address);
bool networkReady();
void begin(void (*beforePortal)());
void tick();
bool ready();
bool configuring();
const String& identifier();
const String& session();
void reconnectSession();
int request(const String& path, const String* payload, String* reply, const char* sampleId = nullptr);
bool download(const String& path, size_t size, Stream& output);
#if __has_include("FirmwareBuild.h")
#include "FirmwareBuild.h"
#endif
#ifndef SMARTFARM_FIRMWARE_BUILD
#define SMARTFARM_FIRMWARE_BUILD 10100
#endif
#ifndef SMARTFARM_FIRMWARE_VERSION
#define SMARTFARM_FIRMWARE_VERSION "1.1.0"
#endif
inline constexpr char VERSION[] = SMARTFARM_FIRMWARE_VERSION;
inline constexpr uint32_t BUILD = SMARTFARM_FIRMWARE_BUILD;
}
