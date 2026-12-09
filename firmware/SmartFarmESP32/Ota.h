#pragma once

#include <Arduino.h>

namespace ota {
inline constexpr char BOARD[] = "esp32-sen66-v1";
void begin(void (*safeOutput)());
uint32_t capacity();
bool blocksRelay();
void tick(bool serverContact, bool sensorReady);
}

