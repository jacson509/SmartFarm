#include <SS_Lunettes_Sans_Lunettes_inferencing.h>
#include "edge-impulse-sdk/dsp/image/image.hpp"
#include <HTTPClient.h>
#include <WiFi.h>
#include <cmath>
#include <esp_camera.h>
#include <esp_heap_caps.h>
#include <img_converters.h>

// Renseigner le Wi-Fi et l'adresse du serveur Node-RED avant le téléversement.
constexpr char WIFI_SSID[] = "";
constexpr char WIFI_PASSWORD[] = "";
constexpr char NODE_RED_URL[] = "http://192.168.20.191:1880";

constexpr float CONFIDENCE_THRESHOLD = 0.80f;
constexpr uint32_t PREDICTION_INTERVAL_MS = 1000;
constexpr uint32_t IMAGE_INTERVAL_MS = 5000;
constexpr uint16_t HTTP_TIMEOUT_MS = 2000;
constexpr uint32_t FRAME_WIDTH = 320;
constexpr uint32_t FRAME_HEIGHT = 240;
constexpr size_t RGB_BUFFER_BYTES = FRAME_WIDTH * FRAME_HEIGHT * 3;

#if !defined(EI_CLASSIFIER_SENSOR) || EI_CLASSIFIER_SENSOR != EI_CLASSIFIER_SENSOR_CAMERA
#error "Ce sketch exige le modèle Edge Impulse pour caméra."
#endif

static_assert(EI_CLASSIFIER_INPUT_WIDTH <= FRAME_WIDTH &&
              EI_CLASSIFIER_INPUT_HEIGHT <= FRAME_HEIGHT,
              "Le modèle doit accepter une image de taille QVGA ou inférieure.");

static uint8_t *rgbBuffer = nullptr;
static uint32_t lastPredictionAt = 0;
static uint32_t lastImageAttemptAt = 0;
static bool imageAttempted = false;

static esp_err_t initCamera() {
    camera_config_t config = {};
    // ESP32-CAM AI Thinker, capteur au format JPEG QVGA.
    config.pin_pwdn = 32;
    config.pin_reset = -1;
    config.pin_xclk = 0;
    config.pin_sccb_sda = 26;
    config.pin_sccb_scl = 27;
    config.pin_d7 = 35;
    config.pin_d6 = 34;
    config.pin_d5 = 39;
    config.pin_d4 = 36;
    config.pin_d3 = 21;
    config.pin_d2 = 19;
    config.pin_d1 = 18;
    config.pin_d0 = 5;
    config.pin_vsync = 25;
    config.pin_href = 23;
    config.pin_pclk = 22;
    config.xclk_freq_hz = 20000000;
    config.ledc_timer = LEDC_TIMER_0;
    config.ledc_channel = LEDC_CHANNEL_0;
    config.pixel_format = PIXFORMAT_JPEG;
    config.frame_size = FRAMESIZE_QVGA;
    config.jpeg_quality = 12;
    config.fb_count = 1;
    config.fb_location = CAMERA_FB_IN_PSRAM;
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

    const esp_err_t result = esp_camera_init(&config);
    if (result == ESP_OK) {
        sensor_t *sensor = esp_camera_sensor_get();
        if (sensor && sensor->id.PID == OV3660_PID) {
            sensor->set_vflip(sensor, 1);
            sensor->set_brightness(sensor, 1);
            sensor->set_saturation(sensor, 0);
        }
    }
    return result;
}

static void postToNodeRed(const char *path, const char *contentType,
                          uint8_t *data, size_t length) {
    if (WiFi.status() != WL_CONNECTED) {
        return;
    }
    WiFiClient transport;
    HTTPClient http;
    const String url = String(NODE_RED_URL) + path;
    if (!http.begin(transport, url)) {
        Serial.printf("Impossible d'ouvrir %s\n", url.c_str());
        return;
    }
    http.setConnectTimeout(HTTP_TIMEOUT_MS);
    http.setTimeout(HTTP_TIMEOUT_MS);
    http.addHeader("Content-Type", contentType);
    const int status = http.POST(data, length);
    Serial.printf("POST %s : %d\n", path, status);
    if (status >= 200 && status < 300 && strcmp(path, "/prediction") == 0) {
        Serial.println(http.getString());
    }
    http.end();
}

static void sendPrediction(const String &label, float confidence) {
    // Seuls les libellés reconnus et le libellé Indetermine arrivent ici.
    char payload[128];
    const int length = snprintf(payload, sizeof(payload),
                                "{\"label\":\"%s\",\"confidence\":%.4f}",
                                label.c_str(), static_cast<double>(confidence));
    if (length > 0 && static_cast<size_t>(length) < sizeof(payload)) {
        postToNodeRed("/prediction", "application/json",
                      reinterpret_cast<uint8_t *>(payload), static_cast<size_t>(length));
    }
}

static int readPixels(size_t offset, size_t length, float *out) {
    const uint8_t *pixel = rgbBuffer + offset * 3;
    for (size_t i = 0; i < length; ++i, pixel += 3) {
        out[i] = (static_cast<uint32_t>(pixel[2]) << 16) |
                 (static_cast<uint32_t>(pixel[1]) << 8) | pixel[0];
    }
    return 0;
}

static bool classifyFrame(const camera_fb_t &frame, ei_impulse_result_t &result) {
    if (frame.format != PIXFORMAT_JPEG || frame.width != FRAME_WIDTH ||
        frame.height != FRAME_HEIGHT ||
        !fmt2rgb888(frame.buf, frame.len, frame.format, rgbBuffer)) {
        Serial.println("JPEG QVGA invalide ou conversion impossible.");
        return false;
    }
    if (EI_CLASSIFIER_INPUT_WIDTH != FRAME_WIDTH || EI_CLASSIFIER_INPUT_HEIGHT != FRAME_HEIGHT) {
        ei::image::processing::crop_and_interpolate_rgb888(
            rgbBuffer, FRAME_WIDTH, FRAME_HEIGHT, rgbBuffer,
            EI_CLASSIFIER_INPUT_WIDTH, EI_CLASSIFIER_INPUT_HEIGHT);
    }
    ei::signal_t signal;
    signal.total_length = EI_CLASSIFIER_INPUT_WIDTH * EI_CLASSIFIER_INPUT_HEIGHT;
    signal.get_data = readPixels;
    const EI_IMPULSE_ERROR status = run_classifier(&signal, &result, false);
    if (status != EI_IMPULSE_OK) {
        Serial.printf("Erreur Edge Impulse : %d\n", static_cast<int>(status));
    }
    return status == EI_IMPULSE_OK;
}

// Le flux fourni inverse la signification des classes. Garder le libellé
// du modèle dans le JSON et privilégier la classe qui signale une absence
// de lunettes dans le flux quand plusieurs personnes sont détectées.
static bool selectModelLabel(const char *rawLabel, bool &meansNoGlasses) {
    String normalized(rawLabel);
    normalized.toLowerCase();
    normalized.replace("_", " ");
    normalized.trim();
    meansNoGlasses = normalized == "lunette" || normalized == "lunettes" ||
                     normalized == "avec lunette" || normalized == "avec lunettes";
    return meansNoGlasses || normalized == "sans lunette" || normalized == "sans lunettes";
}

static void publishClassification(const ei_impulse_result_t &result) {
    const char *label = nullptr;
    float confidence = 0;
#if EI_CLASSIFIER_OBJECT_DETECTION == 1
    bool selectedMeansNoGlasses = false;
    bool uncertain = false;
    for (uint32_t i = 0; i < result.bounding_boxes_count; ++i) {
        const auto &box = result.bounding_boxes[i];
        if (box.value <= 0) {
            continue;
        }
        bool meansNoGlasses = false;
        if (!std::isfinite(box.value) || box.value < CONFIDENCE_THRESHOLD ||
            !selectModelLabel(box.label, meansNoGlasses)) {
            uncertain = true;
            continue;
        }
        if (!label || (meansNoGlasses && !selectedMeansNoGlasses) ||
            (meansNoGlasses == selectedMeansNoGlasses && box.value > confidence)) {
            label = box.label;
            confidence = box.value;
            selectedMeansNoGlasses = meansNoGlasses;
        }
    }
    if (uncertain && !selectedMeansNoGlasses) {
        label = nullptr;
    }
#else
    for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; ++i) {
        const float value = result.classification[i].value;
        if (std::isfinite(value) && value > confidence) {
            confidence = value;
            label = ei_classifier_inferencing_categories[i];
        }
    }
#endif
    bool meansNoGlasses = false;
    if (!label || confidence < CONFIDENCE_THRESHOLD || !selectModelLabel(label, meansNoGlasses)) {
        sendPrediction("Indetermine", confidence);
        return;
    }
    String originalLabel(label);
    originalLabel.trim();
    sendPrediction(originalLabel, confidence);
}

void setup() {
    Serial.begin(115200);
    if (WIFI_SSID[0] == '\0') {
        Serial.println("Renseigner WIFI_SSID et WIFI_PASSWORD dans le sketch.");
        return;
    }
    rgbBuffer = static_cast<uint8_t *>(heap_caps_malloc(
        RGB_BUFFER_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    if (!rgbBuffer) {
        Serial.println("PSRAM indisponible. Vérifier le modèle de carte et la PSRAM.");
        return;
    }
    const esp_err_t cameraStatus = initCamera();
    if (cameraStatus != ESP_OK) {
        Serial.printf("Erreur d'initialisation de la caméra : 0x%x\n", cameraStatus);
        heap_caps_free(rgbBuffer);
        rgbBuffer = nullptr;
        return;
    }
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.println("Connexion au Wi-Fi pour joindre Node-RED.");
}

void loop() {
    if (!rgbBuffer || WiFi.status() != WL_CONNECTED) {
        delay(250);
        return;
    }
    const uint32_t now = millis();
    if (now - lastPredictionAt < PREDICTION_INTERVAL_MS) {
        delay(20);
        return;
    }
    lastPredictionAt = now;

    camera_fb_t *frame = esp_camera_fb_get();
    if (!frame) {
        Serial.println("Capture impossible.");
        sendPrediction("Indetermine", 0);
        return;
    }

    ei_impulse_result_t result = {};
    if (classifyFrame(*frame, result)) {
        publishClassification(result);
    } else {
        sendPrediction("Indetermine", 0);
    }

    if (frame->format == PIXFORMAT_JPEG &&
        (!imageAttempted || now - lastImageAttemptAt >= IMAGE_INTERVAL_MS)) {
        imageAttempted = true;
        lastImageAttemptAt = now;
        // Envoyer le JPEG de la même capture que la prédiction.
        postToNodeRed("/camera/upload", "image/jpeg", frame->buf, frame->len);
    }
    esp_camera_fb_return(frame);
}
