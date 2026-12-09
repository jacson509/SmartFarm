#include "Ota.h"
#include "Provisioning.h"

#include <ArduinoJson.h>
#include <Preferences.h>
#include <esp_ota_ops.h>
#include <esp_random.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>

#if __has_include("OtaTrust.h")
#include "OtaTrust.h"
#endif
#ifndef SMARTFARM_OTA_RELEASE_KEY
#define SMARTFARM_OTA_RELEASE_KEY ""
#endif
#ifndef SMARTFARM_OTA_CONTROL_KEY
#define SMARTFARM_OTA_CONTROL_KEY ""
#endif

extern "C" bool verifyRollbackLater() { return true; }

namespace ota {
namespace {
constexpr uint32_t HEALTH_TIMEOUT = 120000;
constexpr uint32_t DOWNLOAD_TIMEOUT = 120000;
constexpr uint32_t POLL_MS = 20000;
constexpr uint32_t JOURNAL_VERSION = 1;

struct Journal {
  uint32_t format, job, build;
};
struct Release {
  uint32_t job, build, size;
  String board, version, hash, signature, authorization, action;
};

Preferences journalStore;
Journal journal{};
bool storageReady, pendingVerification, busy;
uint32_t bootAt, pollAt;
void (*makeSafe)() = nullptr;

bool due(uint32_t now, uint32_t deadline) {
  return static_cast<int32_t>(now - deadline) >= 0;
}

String hex(const uint8_t* input, size_t size) {
  String result;
  result.reserve(size * 2);
  for (size_t i = 0; i < size; ++i) {
    char text[3];
    snprintf(text, sizeof(text), "%02x", input[i]);
    result += text;
  }
  return result;
}

int digit(char ch) {
  if (ch >= '0' && ch <= '9') return ch - '0';
  return ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : -1;
}

bool signatureValid(const char* pem, const String& text, const String& signature) {
  if (signature.length() < 120 || signature.length() > 160 || signature.length() % 2) return false;
  uint8_t der[80], digest[32];
  for (size_t i = 0; i < signature.length() / 2; ++i) {
    const int hi = digit(signature[i * 2]), lo = digit(signature[i * 2 + 1]);
    if (hi < 0 || lo < 0) return false;
    der[i] = (hi << 4) | lo;
  }
  if (mbedtls_sha256(reinterpret_cast<const uint8_t*>(text.c_str()), text.length(), digest, 0)) return false;
  mbedtls_pk_context key;
  mbedtls_pk_init(&key);
  const bool valid = !mbedtls_pk_parse_public_key(&key, reinterpret_cast<const uint8_t*>(pem), strlen(pem) + 1) &&
      mbedtls_pk_can_do(&key, MBEDTLS_PK_ECDSA) &&
      !mbedtls_pk_verify(&key, MBEDTLS_MD_SHA256, digest, sizeof(digest), der, signature.length() / 2);
  mbedtls_pk_free(&key);
  return valid;
}

String endpoint() {
  return String("/api/v1/iot/devices/") + provisioning::identifier() + "/ota/";
}

bool report(uint32_t job, const char* state, int progress, const char* detail = "", bool terminal = false) {
  JsonDocument data;
  data["state"] = state;
  data["progress"] = progress;
  data["detail"] = detail;
  String body;
  serializeJson(data, body);
  const int status = provisioning::request(endpoint() + String(job) + "/progress/", &body, nullptr);
  return status == 204 || (terminal && (status == 409 || status == 404));
}

bool readOffer(const String& challenge, Release& release) {
  String reply;
  if (provisioning::request(endpoint() + "?challenge=" + challenge, nullptr, &reply) != 200) return false;
  JsonDocument data;
  if (deserializeJson(data, reply) || data["job"].isNull()) return false;
  release = {
    data["job"] | 0UL, data["build"] | 0UL, data["size"] | 0UL, data["board"] | "", data["version"] | "",
    data["sha256"] | "", data["signature"] | "", data["authorization"] | "", data["action"] | "",
  };
  if (!release.job || release.board != BOARD || !release.build || release.size < 256 || release.size > capacity() ||
      release.hash.length() != 64 || !release.version.length() || release.version.length() > 32) return false;
  if (release.action == "update" ? release.build <= provisioning::BUILD
      : release.action != "rollback" || release.build >= provisioning::BUILD) return false;
  const String manifest = String("smartfarm-release-v1\n") + BOARD + "\n" + release.version + "\n" +
      release.build + "\n" + release.size + "\n" + release.hash + "\n";
  const String authorization = String("smartfarm-job-v1\n") + provisioning::identifier() + "\n" +
      release.job + "\n" + challenge + "\n" + release.action + "\n" + release.build + "\n" + release.hash + "\n";
  return signatureValid(SMARTFARM_OTA_RELEASE_KEY, manifest, release.signature) &&
         signatureValid(SMARTFARM_OTA_CONTROL_KEY, authorization, release.authorization);
}

class ImageWriter : public Stream {
 public:
  ImageWriter(esp_ota_handle_t update, const Release& release)
      : handle(update), job(release.job), expected(release.size), endsAt(millis() + DOWNLOAD_TIMEOUT) {
    mbedtls_sha256_init(&hash);
    failed = mbedtls_sha256_starts(&hash, 0) != 0;
  }
  ~ImageWriter() { mbedtls_sha256_free(&hash); }
  int available() override { return 0; }
  int read() override { return -1; }
  int peek() override { return -1; }
  size_t write(uint8_t value) override { return write(&value, 1); }
  size_t write(const uint8_t* data, size_t length) override {
    if (failed || length > expected - written || due(millis(), endsAt) ||
        esp_ota_write(handle, data, length) != ESP_OK || mbedtls_sha256_update(&hash, data, length)) {
      failed = true;
      return 0;
    }
    written += length;
    const uint32_t bucket = (written * 4) / expected;
    if (bucket > milestone && bucket < 4) {
      milestone = bucket;
      report(job, "downloading", progress());
    }
    return length;
  }
  bool matches(const String& expectedHash) {
    uint8_t digest[32];
    return !failed && written == expected && !mbedtls_sha256_finish(&hash, digest) &&
           hex(digest, sizeof(digest)) == expectedHash;
  }
  int progress() const { return 5 + (written * 85) / expected; }

 private:
  esp_ota_handle_t handle;
  uint32_t job, expected, endsAt;
  uint32_t written = 0, milestone = 0;
  bool failed = false;
  mbedtls_sha256_context hash;
};

void install(const Release& release) {
  busy = true;
  if (makeSafe) makeSafe();
  if (!report(release.job, "downloading", 5)) {
    busy = false;
    return;
  }
  const auto* partition = esp_ota_get_next_update_partition(nullptr);
  esp_ota_handle_t handle;
  if (!partition || release.size > partition->size || esp_ota_begin(partition, release.size, &handle) != ESP_OK) {
    report(release.job, "failed", 5, "Partition OTA indisponible.");
    busy = false;
    return;
  }
  ImageWriter writer(handle, release);
  if (!provisioning::download(endpoint() + String(release.job) + "/image/", release.size, writer) ||
      !writer.matches(release.hash)) {
    esp_ota_abort(handle);
    report(release.job, "failed", writer.progress(), "Téléchargement incomplet ou intégrité invalide.");
    busy = false;
    return;
  }
  if (esp_ota_end(handle) != ESP_OK) {
    report(release.job, "failed", 90, "Image rejetée par l’ESP32.");
    busy = false;
    return;
  }
  Journal next{JOURNAL_VERSION, release.job, release.build};
  if (journalStore.putBytes("job", &next, sizeof(next)) != sizeof(next) ||
      !report(release.job, "rebooting", 95) ||
      esp_ota_set_boot_partition(partition) != ESP_OK) {
    journalStore.remove("job");
    report(release.job, "failed", 95, "Le démarrage de la nouvelle version a échoué.");
    busy = false;
    return;
  }
  ESP.restart();
}
}

void begin(void (*safeOutput)()) {
  makeSafe = safeOutput;
  bootAt = millis();
  storageReady = journalStore.begin("sf-ota", false);
  if (storageReady && journalStore.getBytesLength("job") == sizeof(journal)) {
    journalStore.getBytes("job", &journal, sizeof(journal));
  }
  esp_ota_img_states_t state;
  pendingVerification = esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
                        state == ESP_OTA_IMG_PENDING_VERIFY;
}

uint32_t capacity() {
  const auto* partition = esp_ota_get_next_update_partition(nullptr);
  return storageReady && partition && strlen(SMARTFARM_OTA_RELEASE_KEY) &&
         strlen(SMARTFARM_OTA_CONTROL_KEY) ? partition->size : 0;
}

bool blocksRelay() { return busy || pendingVerification; }

void tick(bool serverContact, bool sensorReady) {
  const uint32_t now = millis();
  if (pendingVerification) {
    if (makeSafe) makeSafe();
    if (journal.format == JOURNAL_VERSION && journal.build == provisioning::BUILD &&
        serverContact && sensorReady && esp_ota_mark_app_valid_cancel_rollback() == ESP_OK) {
      pendingVerification = false;
    } else if (due(now, bootAt + HEALTH_TIMEOUT)) {
      esp_ota_mark_app_invalid_rollback_and_reboot();
      ESP.restart();
    }
    return;
  }
  if (!serverContact || !capacity() || !due(now, pollAt)) return;
  pollAt = now + POLL_MS;
  if (journal.format == JOURNAL_VERSION && journal.job) {
    const bool confirmed = journal.build == provisioning::BUILD;
      if (report(journal.job, confirmed ? "confirmed" : "rolled_back", confirmed ? 100 : 95, "", true)) {
      journalStore.remove("job");
      journal = {};
    }
    return;
  }
  uint8_t random[16];
  esp_fill_random(random, sizeof(random));
  Release release{};
  if (readOffer(hex(random, sizeof(random)), release)) install(release);
}
}

