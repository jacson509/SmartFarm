#pragma once

#include <Arduino.h>

namespace mqttBridge {
void begin();
void configure(bool network, bool local);
void sample(const String& body, const char* id);
void relayState(bool on);
bool nextCommand(bool& on);
}

