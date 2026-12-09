#include "Provisioning.h"
#include "Portal.h"
#if __has_include("ProvisioningSite.h")
#include "ProvisioningSite.h"
#endif
#ifndef SMARTFARM_SITE_URL
#define SMARTFARM_SITE_URL ""
#endif
#ifndef SMARTFARM_SITE_CA
#define SMARTFARM_SITE_CA ""
#endif
#ifndef SMARTFARM_SITE_NTP
#define SMARTFARM_SITE_NTP "pool.ntp.org"
#endif
#include <ArduinoJson.h>
#include <DNSServer.h>
#include <ESPmDNS.h>
#include <HTTPClient.h>
#include <NetworkClientSecure.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_mac.h>
#include <esp_random.h>
#include <esp_wifi.h>
#include <time.h>
#include <vector>

namespace provisioning {
namespace {
constexpr int BUTTON = 27;
constexpr uint32_t AP_DURATION = 300000;
const IPAddress PORTAL_IP(192, 168, 4, 1);
constexpr char PORTAL_HOST[] = "192.168.4.1";
constexpr char PORTAL_HOST_PORT[] = "192.168.4.1:80";
constexpr char PORTAL_URL[] = "http://192.168.4.1";
constexpr char PORTAL_URL_PORT[] = "http://192.168.4.1:80";
constexpr char PORTAL_NONCE_HEADER[] = "X-SmartFarm-Nonce";
constexpr uint32_t CONNECT_LIMIT = 20000;
constexpr uint32_t SETUP_LIMIT = 45000;
constexpr uint32_t MIN_RETRY = 2000;
constexpr uint32_t MAX_RETRY = 60000;
constexpr uint32_t MIN_TIME = 1704067200;

struct Settings {
  String ssid, pass, server, ca, key;
  bool local = false;
  MqttSettings mqtt;
};

Preferences nvs;
void (*safeOutput)() = nullptr;
WebServer web(PORTAL_IP, 80);
DNSServer dns;
Settings active, candidate;
String id, labelKey, nonce, connectionId, pendingCode, note, serialInput;
bool storageOk, portal, connected, provisional, saved, resetArmed, bootHeld;
bool buttonRaw, buttonStable, pressedHandled, mdnsReady, wifiScanReady;
bool allowPortDiscovery, noteError, joinPending;
uint32_t buttonChanged, heldSince, closeAt, wifiAt, wifiDelay = MIN_RETRY, deadline, wifiDeadline, scanAt, joinAt;

bool due(uint32_t when) {
  return static_cast<int32_t>(millis() - when) >= 0;
}

String randomHex(size_t bytes) {
  String result;
  result.reserve(bytes * 2);
  for (size_t i = 0; i < bytes; ++i) {
    const uint8_t value = static_cast<uint8_t>(esp_random());
    char hex[3];
    snprintf(hex, sizeof(hex), "%02x", value);
    result += hex;
  }
  return result;
}

bool validUrl(const String& url) {
  const int scheme = url.startsWith("https://") ? 8 : (url.startsWith("http://") ? 7 : 0);
  if (!scheme || url.length() <= scheme || url.length() > 180) return false;
  const int colon = url.indexOf(':', scheme);
  const int limit = colon < 0 ? url.length() : colon;
  if (limit == scheme) return false;
  for (int i = scheme; i < limit; ++i) {
    const char c = url[i];
    if (!(isalnum(static_cast<unsigned char>(c)) || c == '-' || c == '.')) return false;
  }
  if (colon < 0) return true;
  if (url.length() == colon + 1 || url.length() > colon + 6) return false;
  for (unsigned int i = colon + 1; i < url.length(); ++i) if (!isdigit(url[i])) return false;
  const int port = url.substring(colon + 1).toInt();
  return port > 0 && port <= 65535;
}

String serverHost(const String& url) {
  if (!validUrl(url)) return "";
  const int scheme = url.startsWith("https://") ? 8 : 7;
  const int colon = url.indexOf(':', scheme);
  String host = colon < 0 ? url.substring(scheme) : url.substring(scheme, colon);
  host.toLowerCase();
  return host;
}

bool validCA(const String& cert) {
  return cert.length() <= 4096 && cert.startsWith("-----BEGIN CERTIFICATE-----")
         && cert.indexOf("-----END CERTIFICATE-----") >= 0;
}

bool sameServerIdentity(const Settings& left, const Settings& right) {
  return left.local == right.local && left.ca == right.ca && validUrl(left.server) &&
         serverHost(left.server) == serverHost(right.server);
}

bool validCode(const String& code) {
  if (code.length() != 22) return false;
  for (unsigned int i = 0; i < code.length(); ++i) {
    const char c = code[i];
    if (!(isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '-')) return false;
  }
  return true;
}

Settings decode(JsonDocument& data) {
  Settings settings{data["ssid"] | "", data["pass"] | "", data["server"] | "",
                    data["ca"] | "", data["key"] | ""};
  settings.local = data["local"] | false;
  auto mqtt = data["mqtt"];
  settings.mqtt.enabled = mqtt["enabled"] | false;
  settings.mqtt.legacy = mqtt["legacy"] | settings.local;
  settings.mqtt.port = mqtt["port"] | (settings.local ? 1883 : 8883);
  settings.mqtt.host = mqtt["host"] | (settings.local ? "192.168.20.191" : "");
  settings.mqtt.user = mqtt["user"] | "";
  settings.mqtt.password = mqtt["password"] | "";
  settings.mqtt.ca = mqtt["ca"] | "";
  settings.mqtt.dataTopic = mqtt["data"] | "air/qualite/mesures";
  settings.mqtt.stateTopic = mqtt["state"] | "air/qualite/relais/etat";
  settings.mqtt.commandTopic = mqtt["command"] | "air/qualite/relais/commande";
  return settings;
}

String stored(const char* slot) {
  const size_t size = nvs.getBytesLength(slot);
  if (!size || size > 6000) return "";
  std::vector<char> raw(size + 1, '\0');
  if (nvs.getBytes(slot, raw.data(), size) != size) return "";
  return String(raw.data());
}

bool persist(const char* slot, const Settings& settings, const String& code = "") {
  JsonDocument data;
  data["ssid"] = settings.ssid;
  data["pass"] = settings.pass;
  data["server"] = settings.server;
  data["ca"] = settings.ca;
  data["key"] = settings.key;
  data["local"] = settings.local;
  auto mqtt = data["mqtt"].to<JsonObject>();
  mqtt["enabled"] = settings.mqtt.enabled;
  mqtt["legacy"] = settings.mqtt.legacy;
  mqtt["port"] = settings.mqtt.port;
  mqtt["host"] = settings.mqtt.host;
  mqtt["user"] = settings.mqtt.user;
  mqtt["password"] = settings.mqtt.password;
  mqtt["ca"] = settings.mqtt.ca;
  mqtt["data"] = settings.mqtt.dataTopic;
  mqtt["state"] = settings.mqtt.stateTopic;
  mqtt["command"] = settings.mqtt.commandTopic;
  if (code.length()) data["code"] = code;
  String raw;
  serializeJson(data, raw);
  return storageOk && raw.length() <= 6000 &&
         nvs.putBytes(slot, raw.c_str(), raw.length()) == raw.length();
}

void deviceHeaders(HTTPClient& http, const Settings& settings) {
  http.addHeader("X-Device-ID", id);
  http.addHeader("X-Device-Key", settings.key);
  http.addHeader("X-Device-Session", connectionId);
}

bool startHttp(HTTPClient& http, NetworkClient& plain, NetworkClientSecure& tls,
               const Settings& settings, const String& path, uint16_t timeout) {
  if (!validUrl(settings.server) || settings.local != settings.server.startsWith("http://")) return false;
  http.setConnectTimeout(timeout);
  http.setTimeout(timeout);
  http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
  if (settings.local) {
    IPAddress address;
    if (!localAddress(serverHost(settings.server), address)) return false;
    const int colon = settings.server.indexOf(':', 7);
    const int port = colon >= 0 ? settings.server.substring(colon + 1).toInt() : 80;
    return http.begin(plain, address.toString(), port, path, false);
  }
  if (!validCA(settings.ca) || time(nullptr) < MIN_TIME) return false;
  tls.setCACert(settings.ca.c_str());
  tls.setHandshakeTimeout(2);
  return http.begin(tls, settings.server + path);
}

int exchange(const Settings& settings, const String& path, const String* payload, String* reply,
             bool authenticate, const char* sampleId = nullptr) {
  NetworkClient plain;
  NetworkClientSecure tls;
  HTTPClient http;
  if (!startHttp(http, plain, tls, settings, path, 950)) return -1;
  const char* headers[] = {"X-SmartFarm-Mode"};
  http.collectHeaders(headers, 1);
  http.addHeader("Accept", "application/json");
  if (authenticate) deviceHeaders(http, settings);
  if (sampleId) http.addHeader("X-SmartFarm-Sample", sampleId);
  if (payload) http.addHeader("Content-Type", "application/json");
  const int result = payload ? http.POST(*payload) : http.GET();
  if (settings.local && path == "/api/v1/iot/health/" && http.header("X-SmartFarm-Mode") != "local") {
    http.end();
    return -1;
  }
  if (reply && result >= 200 && result < 300 && http.getSize() > 0 && http.getSize() <= 1800) {
    *reply = http.getString();
  }
  http.end();
  return result;
}

bool stationReady() {
  return WiFi.status() == WL_CONNECTED;
}

void join(const Settings& value) {
  WiFi.disconnect(false, false);
  if (value.ssid.length()) WiFi.begin(value.ssid.c_str(), value.pass.c_str());
}

void sendJson(const JsonDocument& doc, int code = 200) {
  String result;
  serializeJson(doc, result);
  web.sendHeader("Cache-Control", "no-store");
  web.send(code, "application/json", result);
}

void message(const char* text, int code = 200) {
  JsonDocument out;
  out["message"] = text;
  sendJson(out, code);
}

bool apRequest() {
  const IPAddress ap = WiFi.softAPIP();
  const IPAddress peer = web.client().remoteIP();
  if (!portal || ap != PORTAL_IP || web.client().localIP() != ap || peer.type() != IPv4) return false;
  const IPAddress mask = WiFi.softAPSubnetMask();
  const uint32_t network = uint32_t(ap) & uint32_t(mask);
  const uint32_t address = uint32_t(peer);
  return uint32_t(mask) && (address & uint32_t(mask)) == network &&
         peer != ap && address != network && address != (network | ~uint32_t(mask));
}

bool verifiedForm() {
  const String origin = web.header("Origin");
  const String fetchSite = web.header("Sec-Fetch-Site");
  if ((web.hasHeader("Origin") && origin != PORTAL_URL && origin != PORTAL_URL_PORT) ||
      (web.hasHeader("Sec-Fetch-Site") && fetchSite != "same-origin")) {
    message("Ouvre directement le portail SmartFarm pour modifier les réglages.", 403);
    return false;
  }
  if (nonce.length() && web.header(PORTAL_NONCE_HEADER) == nonce) return true;
  JsonDocument out;
  out["reason"] = "portal_session_expired";
  out["message"] = "La session du portail a expiré. Réessaie avec le bouton Connecter mon appareil.";
  sendJson(out, 409);
  return false;
}

void state() {
  JsonDocument out;
  out["id"] = id;
  out["nonce"] = nonce;
  out["server"] = active.server.length() ? active.server : String(SMARTFARM_SITE_URL);
  out["associated"] = active.key.length() == 64;
  out["mode"] = active.local ? "local" : "secure";
  auto mqtt = out["mqtt"].to<JsonObject>();
  mqtt["enabled"] = active.mqtt.enabled;
  mqtt["legacy"] = active.mqtt.legacy;
  mqtt["host"] = active.mqtt.host;
  mqtt["port"] = active.mqtt.port;
  mqtt["user"] = active.mqtt.user;
  mqtt["data"] = active.mqtt.dataTopic;
  mqtt["state"] = active.mqtt.stateTopic;
  mqtt["command"] = active.mqtt.commandTopic;
  out["error"] = noteError;
  out["ssid"] = active.ssid;
  out["busy"] = provisional;
  out["done"] = saved;
  out["message"] = note;
  sendJson(out);
}

bool validTopic(const String& topic) {
  return topic.length() && topic.length() <= 100 &&
         topic.indexOf('+') < 0 && topic.indexOf('#') < 0 &&
         !topic.startsWith("smartfarm/v1/") && !topic.startsWith("$");
}

bool readMqtt(Settings& settings) {
  auto& mqtt = settings.mqtt;
  mqtt.enabled = web.arg("mqtt_enabled") == "on";
  mqtt.legacy = web.arg("mqtt_legacy") == "on";
  mqtt.host = web.arg("mqtt_host");
  mqtt.host.trim();
  mqtt.user = web.arg("mqtt_user");
  mqtt.password = web.arg("mqtt_password");
  mqtt.ca = web.arg("mqtt_ca");
  mqtt.ca.trim();
  const String port = web.arg("mqtt_port");
  if (port.length() > 5) return false;
  for (unsigned int i = 0; i < port.length(); ++i) if (!isdigit(port[i])) return false;
  if (port.length() && (port.toInt() < 1 || port.toInt() > 65535)) return false;
  mqtt.port = port.length() ? port.toInt() : (settings.local ? 1883 : 8883);
  if (!mqtt.host.length() && settings.local) mqtt.host = "192.168.20.191";
  mqtt.dataTopic = web.arg("mqtt_data");
  mqtt.stateTopic = web.arg("mqtt_state");
  mqtt.commandTopic = web.arg("mqtt_command");
  if (!mqtt.dataTopic.length()) mqtt.dataTopic = "air/qualite/mesures";
  if (!mqtt.stateTopic.length()) mqtt.stateTopic = "air/qualite/relais/etat";
  if (!mqtt.commandTopic.length()) mqtt.commandTopic = "air/qualite/relais/commande";
  const bool sameBroker = settings.local == active.local && mqtt.host == active.mqtt.host && mqtt.port == active.mqtt.port;
  if (sameBroker) {
    if (!mqtt.password.length() && mqtt.user == active.mqtt.user && !web.hasArg("mqtt_forget_password")) {
      mqtt.password = active.mqtt.password;
    }
    if (!mqtt.ca.length()) mqtt.ca = active.mqtt.ca;
  }
  if (settings.local) mqtt.ca = "";
  if (!mqtt.enabled) return true;
  const String authority = String(settings.local ? "http://" : "https://") + mqtt.host + ":" + mqtt.port;
  return validUrl(authority) &&
         mqtt.user.length() <= 80 && mqtt.password.length() <= 128 &&
         (settings.local || (validCA(mqtt.ca) && mqtt.ca.length() <= 2048)) &&
         (!mqtt.legacy || (validTopic(mqtt.dataTopic) && validTopic(mqtt.stateTopic) &&
          validTopic(mqtt.commandTopic) && mqtt.dataTopic != mqtt.stateTopic &&
          mqtt.dataTopic != mqtt.commandTopic && mqtt.stateTopic != mqtt.commandTopic));
}

void save() {
  if (!verifiedForm()) return;
  if (provisional || saved) {
    message("Une configuration est déjà en cours.", 409);
    return;
  }
  Settings settings{web.arg("ssid"), web.arg("password"), web.arg("server"), web.arg("ca"), active.key};
  String code = web.arg("code");
  code.trim();
  settings.server.trim();
  settings.ca.trim();
  settings.local = web.arg("mode") == "local";
  if (settings.local && !active.local && web.arg("local_confirm") != "on") {
    message("Confirme le choix du réseau privé dans Configuration avancée.", 400);
    return;
  }
  const bool manualAddress = settings.server.length() > 0;
  const String trustedUrl = active.local == settings.local && active.server.length()
      ? active.server : (settings.local ? String() : String(SMARTFARM_SITE_URL));
  const String trustedCA = !active.local && active.ca.length() ? active.ca : String(SMARTFARM_SITE_CA);
  if (!manualAddress) settings.server = trustedUrl;
  if (settings.local) settings.ca = "";
  else if (settings.ca.isEmpty() && serverHost(settings.server) == serverHost(trustedUrl)) settings.ca = trustedCA;
  if (settings.pass.isEmpty() && settings.ssid == active.ssid) settings.pass = active.pass;
  if (settings.ssid.isEmpty() || settings.ssid.length() > 32 || settings.pass.length() > 63 ||
      (settings.pass.length() && settings.pass.length() < 8)) {
    message("Vérifie le réseau Wi-Fi choisi et son mot de passe.", 400);
    return;
  }
  if ((!settings.local && (!validUrl(settings.server) || !settings.server.startsWith("https://") || !validCA(settings.ca))) ||
      (settings.local && settings.server.length() && (!validUrl(settings.server) || !settings.server.startsWith("http://")))) {
    message("SmartFarm doit être configuré pour ce site. Demande les réglages à ton administrateur.", 400);
    return;
  }
  if (!readMqtt(settings)) {
    message("Vérifie l’adresse, le port, les topics et le certificat du broker dans Configuration avancée.", 400);
    return;
  }
  if (!code.isEmpty() || !sameServerIdentity(settings, active) || active.key.length() != 64) {
    if (!validCode(code)) {
      message("Vérifie le code d’association fourni par SmartFarm.", 400);
      return;
    }
    settings.key = "";
  }
  allowPortDiscovery = !manualAddress;
  candidate = settings;
  pendingCode = code;
  provisional = true;
  noteError = false;
  closeAt = millis() + AP_DURATION;
  wifiDeadline = millis() + CONNECT_LIMIT;
  deadline = millis() + SETUP_LIMIT;
  note = "Connexion au réseau Wi-Fi…";
  joinPending = true;
  joinAt = millis() + 300;
  message(note.c_str(), 202);
}

void forgetWifi() {
  if (!verifiedForm()) return;
  if (provisional || saved) {
    message("Attendez la fin de la configuration.", 409);
    return;
  }
  Settings cleared = active;
  cleared.ssid = cleared.pass = "";
  if (!persist("settings", cleared)) {
    message("La mémoire de l’appareil est indisponible.", 503);
    return;
  }
  nvs.remove("pending");
  active = cleared;
  WiFi.disconnect(false, true);
  closeAt = millis() + AP_DURATION;
  noteError = false;
  note = "Réseau oublié. Choisis un nouveau Wi-Fi.";
  message(note.c_str());
}

void scan() {
  JsonDocument out;
  if (provisional || saved) {
    out["busy"] = false;
    out["networks"].to<JsonArray>();
    sendJson(out);
    return;
  }
  int found = WiFi.scanComplete();
  if ((found < 0 && found != WIFI_SCAN_RUNNING) || (wifiScanReady && due(scanAt))) {
    WiFi.scanDelete();
    WiFi.scanNetworks(true);
    wifiScanReady = false;
    found = WIFI_SCAN_RUNNING;
  }
  out["busy"] = found == WIFI_SCAN_RUNNING;
  JsonArray networks = out["networks"].to<JsonArray>();
  for (int i = 0; i < found && i < 24; i++) {
    if (WiFi.SSID(i).isEmpty()) continue;
    JsonObject network = networks.add<JsonObject>();
    network["ssid"] = WiFi.SSID(i);
    network["rssi"] = WiFi.RSSI(i);
  }
  if (found >= 0 && !wifiScanReady) {
    scanAt = millis() + 20000;
    wifiScanReady = true;
  }
  sendJson(out);
}

bool serverHealthy(const Settings& settings) {
  String reply;
  JsonDocument response;
  return exchange(settings, "/api/v1/iot/health/", nullptr, &reply, false) == 200 &&
         !deserializeJson(response, reply) && response["provisioning"].as<int>() == 1 &&
         response["service"] == "SmartFarm";
}

bool findVerifiedServer(Settings& settings) {
  if (serverHealthy(settings)) return true;
  if (!allowPortDiscovery) return false;
  if (!mdnsReady) mdnsReady = MDNS.begin(id.c_str());
  if (!mdnsReady) return false;

  const String trustedHost = serverHost(settings.server);
  const int found = MDNS.queryService(settings.local ? "sf-local" : "smartfarm", "tcp");
  if (!trustedHost.length() && (!settings.local || found != 1)) return false;
  unsigned int attempts = 0;
  for (int i = 0; i < found && attempts < 3; i++) {
    String advertisedHost = MDNS.hostname(i);
    advertisedHost.toLowerCase();
    if (advertisedHost.endsWith(".")) advertisedHost.remove(advertisedHost.length() - 1);
    if (trustedHost.length() && advertisedHost != trustedHost && advertisedHost + ".local" != trustedHost) continue;
    if (!MDNS.port(i)) continue;
    const String chosenHost = trustedHost.length() ? trustedHost :
        (advertisedHost.endsWith(".local") ? advertisedHost : advertisedHost + ".local");
    const String alternative = String(settings.local ? "http://" : "https://") + chosenHost + ":" + MDNS.port(i);
    if (alternative == settings.server) continue;
    Settings discovered = settings;
    discovered.server = alternative;
    attempts++;
    if (serverHealthy(discovered)) {
      settings.server = alternative;
      return true;
    }
  }
  return false;
}

void portalStart() {
  if (portal || !storageOk || labelKey.length() < 8) return;
  if (safeOutput) safeOutput();
  connectionId = randomHex(16);
  portal = true;
  saved = false;
  nonce = randomHex(16);
  closeAt = millis() + AP_DURATION;
  WiFi.mode(WIFI_AP_STA);
  if (!WiFi.softAP((String("SmartFarm-Setup-") + id.substring(3)).c_str(), labelKey.c_str(), 1, 0, 1)) {
    portal = false;
    WiFi.mode(WIFI_STA);
    return;
  }
  dns.start(53, "*", WiFi.softAPIP());
  web.begin();
  noteError = false;
  note = "Choisis ton réseau Wi-Fi.";
}

void portalStop() {
  dns.stop();
  web.stop();
  WiFi.scanDelete();
  wifiScanReady = false;
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_STA);
  if (!saved) join(active);
  if (mdnsReady) {
    MDNS.end();
    mdnsReady = false;
  }
  portal = saved = false;
  nonce = "";
  wifiDelay = MIN_RETRY;
  wifiAt = millis();
}

void finish(bool success, const char* text) {
  provisional = false;
  candidate = Settings{};
  pendingCode = "";
  note = text;
  noteError = !success;
  if (success) {
    saved = true;
    closeAt = millis() + 15000;
  } else {
    join(active);
  }
}

bool confirmAccess(const Settings& settings) {
  JsonDocument data;
  data["firmware"] = VERSION;
  data["session"] = connectionId;
  data["relay"] = "OFF";
  String body;
  serializeJson(data, body);
  return exchange(settings, String("/api/v1/iot/devices/") + id + "/heartbeat/", &body, nullptr, true) == 200;
}

bool associateCandidate() {
  JsonDocument pending;
  deserializeJson(pending, stored("pending"));
  const Settings previous = decode(pending);
  const bool resume = previous.key.length() == 64 &&
                      sameServerIdentity(candidate, previous) &&
                      pendingCode == (pending["code"] | "");
  candidate.key = resume ? previous.key : randomHex(32);
  if (resume && confirmAccess(candidate)) return true;
  if (!persist("pending", candidate, pendingCode)) {
    finish(false, "L’appareil ne peut pas enregistrer les réglages. Réessaie.");
    return false;
  }

  JsonDocument data;
  data["identifier"] = id;
  data["key"] = candidate.key;
  data["code"] = pendingCode;
  data["firmware"] = VERSION;
  String body, reply;
  serializeJson(data, body);
  const int result = exchange(candidate, "/api/v1/iot/pair/", &body, &reply, false);
  JsonDocument response;
  if (result != 200 || deserializeJson(response, reply) || response["identifier"] != id) {
    if (result == 429) finish(false, "Trop de tentatives. Attends une minute, puis réessaie.");
    else if (result >= 400 && result < 500) finish(false, "Code refusé. Vérifie-le ou demande un nouveau code.");
    else finish(false, "SmartFarm ne répond pas. Réessaie avec le même code.");
    return false;
  }
  if (!confirmAccess(candidate)) {
    finish(false, "La connexion n’a pas été confirmée. Réessaie avec le même code.");
    return false;
  }
  return true;
}

void testCandidate() {
  if (!provisional) return;
  if (joinPending) {
    if (!due(joinAt)) return;
    joinPending = false;
    if (WiFi.scanComplete() == WIFI_SCAN_RUNNING) esp_wifi_scan_stop();
    WiFi.scanDelete();
    wifiScanReady = false;
    join(candidate);
    return;
  }
  if (!stationReady() || WiFi.SSID() != candidate.ssid) {
    if (due(wifiDeadline)) finish(false, "Impossible de rejoindre ce Wi-Fi. Vérifie le mot de passe et rapproche l’appareil.");
    return;
  }
  if (!candidate.local && time(nullptr) < MIN_TIME) {
    note = "Wi-Fi connecté. Vérification de l’heure…";
    if (due(deadline)) finish(false, "L’appareil ne peut pas vérifier l’heure. Réessaie ou contacte ton administrateur.");
    return;
  }
  note = "Vérification de SmartFarm…";
  if (!findVerifiedServer(candidate)) {
    finish(false, "Impossible de vérifier SmartFarm. Vérifie que le serveur est allumé ou contacte ton administrateur.");
    return;
  }
  if (pendingCode.length()) {
    if (!associateCandidate()) return;
  } else if (!confirmAccess(candidate)) {
    finish(false, "SmartFarm n’a pas confirmé l’accès. Demande un nouveau code d’association.");
    return;
  }
  if (!persist("settings", candidate)) {
    finish(false, "Impossible d’enregistrer. Réessaie avec les mêmes renseignements.");
    return;
  }
  active = candidate;
  nvs.remove("pending");
  finish(true, "Appareil connecté à SmartFarm. Tu peux revenir à ton Wi-Fi habituel.");
}

void checkButton() {
  const bool pressed = digitalRead(BUTTON) == LOW;
  if (pressed != buttonRaw) {
    buttonRaw = pressed;
    buttonChanged = millis();
  }
  if (buttonStable != buttonRaw && millis() - buttonChanged >= 40) {
    buttonStable = buttonRaw;
    if (buttonStable) {
      heldSince = millis();
      pressedHandled = false;
    } else if (resetArmed) {
      if (storageOk) {
        nvs.remove("settings");
        nvs.remove("pending");
        Preferences relayStorage;
        if (relayStorage.begin("sf-relay", false)) {
          relayStorage.remove("last-id");
          relayStorage.end();
        }
      }
      ESP.restart();
    } else {
      bootHeld = false;
    }
  }
  if (!buttonStable || pressedHandled) return;
  if (bootHeld && millis() - heldSince >= 15000) {
    resetArmed = pressedHandled = true;
    Serial.println("Relâchez le bouton pour réinitialiser SmartFarm.");
  } else if (!bootHeld && millis() - heldSince >= 5000) {
    pressedHandled = true;
    portalStart();
  }
}
}  // namespace

void begin(void (*beforePortal)()) {
  safeOutput = beforePortal;
  pinMode(BUTTON, INPUT_PULLUP);
  bootHeld = buttonStable = buttonRaw = digitalRead(BUTTON) == LOW;
  heldSince = buttonChanged = millis();
  uint8_t mac[6]{};
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  char name[16];
  snprintf(name, sizeof(name), "sf-%02x%02x%02x%02x%02x%02x", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  id = name;
  WiFi.persistent(false);
  WiFi.setHostname(id.c_str());
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);
  storageOk = nvs.begin("smartfarm", false);
  if (storageOk) {
    labelKey = nvs.getString("label", "");
    if (labelKey.isEmpty()) {
      labelKey = randomHex(10);
      if (nvs.putString("label", labelKey) != labelKey.length()) storageOk = false;
    }
    JsonDocument data;
    if (!deserializeJson(data, stored("settings"))) active = decode(data);
  }
  connectionId = randomHex(16);
  configTime(0, 0, SMARTFARM_SITE_NTP, "time.nist.gov");
  const char* portalHeaders[] = {"Origin", "Sec-Fetch-Site", PORTAL_NONCE_HEADER};
  web.collectHeaders(portalHeaders, sizeof(portalHeaders) / sizeof(portalHeaders[0]));
  web.on("/", HTTP_GET, []{
    web.sendHeader("Cache-Control", "no-store");
    web.sendHeader("X-Content-Type-Options", "nosniff");
    web.send_P(200, "text/html; charset=utf-8", PORTAL);
  });
  web.on("/state", HTTP_GET, state);
  web.on("/save", HTTP_POST, save);
  web.on("/scan", HTTP_GET, scan);
  web.on("/wifi-reset", HTTP_POST, forgetWifi);
  web.onNotFound([]{
    if (web.method() == HTTP_GET || web.method() == HTTP_HEAD) {
      web.sendHeader("Location", PORTAL_URL);
      web.send(302);
    } else {
      web.send(404);
    }
  });
  // Keep the setup listener and all of its routes on the SoftAP address.
  web.addMiddleware([](WebServer& server, Middleware::Callback next) {
    if (!apRequest()) {
      message("Connecte-toi au réseau Wi-Fi de configuration SmartFarm.", 403);
    } else if (server.hostHeader() == PORTAL_HOST || server.hostHeader() == PORTAL_HOST_PORT) {
      return next();
    } else if (server.method() == HTTP_GET || server.method() == HTTP_HEAD) {
      server.sendHeader("Location", PORTAL_URL);
      server.send(302);
    } else {
      message("Ouvre directement le portail SmartFarm pour modifier les réglages.", 403);
    }
    return false;
  });
  Serial.printf("Identifiant SmartFarm %s\n", id.c_str());
  if (active.ssid.length()) join(active);
  else if (!bootHeld) portalStart();
  wifiAt = millis() + CONNECT_LIMIT;
}

void tick() {
  checkButton();
  while (Serial.available()) {
    const int ch = Serial.read();
    if (ch == '\r' || ch == '\n') {
      if (serialInput == "setup-label" && storageOk && digitalRead(BUTTON) == LOW) {
        Serial.printf("Étiquette SmartFarm %s  SmartFarm-Setup-%s  %s\n",
                      id.c_str(), id.substring(3).c_str(), labelKey.c_str());
      }
      serialInput = "";
    } else if (serialInput.length() < 24) {
      serialInput += static_cast<char>(ch);
    }
  }
  const bool nowConnected = stationReady();
  if (nowConnected != connected) {
    connected = nowConnected;
    connectionId = randomHex(16);
    wifiDelay = MIN_RETRY;
    wifiAt = millis() + MIN_RETRY;
  }
  if (portal) {
    dns.processNextRequest();
    web.handleClient();
    testCandidate();
    if (due(closeAt)) portalStop();
  }
  if (!portal && !connected && !bootHeld && due(wifiAt)) {
    if (!active.ssid.length() || (wifiDelay == MAX_RETRY)) {
      portalStart();
    } else {
      join(active);
    }
    wifiAt = millis() + max(wifiDelay, CONNECT_LIMIT);
    wifiDelay = min(wifiDelay * 2, MAX_RETRY);
  }
}

bool networkReady() { return storageOk && !portal && !bootHeld && stationReady(); }
bool ready() { return networkReady() && active.key.length() && (active.local || time(nullptr) >= MIN_TIME); }
bool localMode() { return active.local; }
const MqttSettings& mqttSettings() { return active.mqtt; }

bool localAddress(const String& host, IPAddress& address) {
  if (!address.fromString(host) && !Network.hostByName(host.c_str(), address)) return false;
  const bool privateAddress = address[0] == 10 || (address[0] == 172 && address[1] >= 16 && address[1] <= 31) ||
                              (address[0] == 192 && address[1] == 168);
  const uint32_t mask = uint32_t(WiFi.subnetMask());
  return privateAddress && address.type() == IPv4 && mask &&
         (uint32_t(address) & mask) == (uint32_t(WiFi.localIP()) & mask);
}
bool configuring() { return portal || bootHeld; }
const String& identifier() { return id; }
const String& session() { return connectionId; }
void reconnectSession() { connectionId = randomHex(16); }

int request(const String& path, const String* payload, String* reply, const char* sampleId) {
  if (!ready()) return -1;
  return exchange(active, path, payload, reply, true, sampleId);
}

bool download(const String& path, size_t size, Stream& output) {
  if (!ready()) return false;
  NetworkClient plain;
  NetworkClientSecure tls;
  HTTPClient http;
  if (!startHttp(http, plain, tls, active, path, 3500)) return false;
  deviceHeaders(http, active);
  const bool result = http.GET() == 200 && http.getSize() == int(size) &&
                      http.writeToStream(&output) == int(size);
  http.end();
  return result;
}
}
