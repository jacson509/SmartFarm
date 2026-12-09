#pragma once

constexpr char PORTAL[] PROGMEM = R"html(<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Configurer SmartFarm</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eef4ef;color:#17362d;font:16px system-ui,sans-serif}
main{max-width:31rem;margin:auto;padding:clamp(1rem,5vw,2rem)}section{background:#fff;border:1px solid #d7e4da;border-radius:1rem;padding:clamp(1rem,5vw,1.75rem)}
h1{margin:0 0 1.4rem;font-size:1.6rem;line-height:1.2}label{display:block;margin:1rem 0 .35rem;font-weight:650}
input,select,textarea,button{font:inherit;min-height:2.75rem;border:1px solid #6c8076;border-radius:.5rem;padding:.55rem}
input:not([type=checkbox]),select,textarea,#connect{width:100%}button{cursor:pointer;background:#e7f1ea;color:#17362d}
#connect{margin-top:1.4rem;background:#205d46;color:white;font-weight:700;border-color:transparent}
button:disabled,select:disabled{opacity:.65;cursor:wait}:focus-visible{outline:2px solid #1f644d;outline-offset:3px}
details{margin-top:1.25rem;border-top:1px solid #d7e4da;padding-top:1rem}summary{cursor:pointer}textarea{resize:vertical}
#status{padding:.75rem .9rem;border-radius:.5rem;background:#eef4ef}#status[data-error="true"]{background:#faede7;color:#752d19}
.line{display:flex;gap:.55rem;align-items:center}.line input{min-height:auto}.hint{font-size:.9rem;margin:.35rem 0;color:#405a4e}
[hidden]{display:none!important}fieldset{margin-top:1rem;border:1px solid #d7e4da;border-radius:.5rem}
</style></head><body>
<main><section><h1>Configurer SmartFarm</h1>
<form id="form" action="/save" method="post">
<label for="wifi">Réseau Wi-Fi</label>
<select id="wifi" disabled><option value="">Recherche des réseaux…</option></select>
<label for="password">Mot de passe Wi-Fi</label>
<input id="password" name="password" type="password" maxlength="63" autocomplete="new-password">
<label for="code">Code d’association</label>
<input id="code" name="code" maxlength="22" autocomplete="off" autocapitalize="off" spellcheck="false">
<p class="hint" id="code-hint" hidden>Laisse le code vide pour changer seulement de Wi-Fi.</p>
<button id="connect" type="submit" disabled>Connecter mon appareil</button>
<p id="status" role="status" aria-live="polite" hidden></p>
<details id="advanced"><summary>Configuration avancée</summary>
<p>Appareil <strong id="device"></strong></p>
<button type="button" id="scan">Actualiser les réseaux</button>
<label for="ssid">Nom du réseau masqué</label>
<input id="ssid" maxlength="32" autocomplete="off" autocapitalize="off">
<label class="line"><input type="checkbox" id="show"> Afficher le mot de passe</label>
<label for="mode">Mode de communication</label>
<select id="mode" name="mode"><option value="secure">HTTPS sécurisé</option><option value="local">HTTP local</option></select>
<label class="line" id="local-choice" hidden><input type="checkbox" name="local_confirm"> Autoriser HTTP et MQTT sur ce réseau privé de confiance</label>
<label for="server">Adresse et port de SmartFarm</label>
<input id="server" name="server" placeholder="https://smartfarm.local:8443" maxlength="180" autocomplete="off">
<label for="ca">Certificat de l’autorité SmartFarm</label>
<textarea id="ca" name="ca" rows="3" maxlength="4096" spellcheck="false"></textarea>
<label for="file">Importer le certificat Django fourni par ton administrateur</label>
<input type="file" id="file" accept=".pem,.crt">
<p class="hint">Pour changer de serveur, utilise l’adresse et le certificat fournis par ton administrateur.</p>
<fieldset>
<legend>MQTT</legend>
<label class="line"><input type="checkbox" id="mqtt_enabled" name="mqtt_enabled"> Activer MQTT</label>
<label for="mqtt_host">Adresse du broker</label><input id="mqtt_host" name="mqtt_host" maxlength="150">
<label for="mqtt_port">Port MQTT</label><input id="mqtt_port" name="mqtt_port" type="number" min="1" max="65535">
<label for="mqtt_user">Utilisateur MQTT</label><input id="mqtt_user" name="mqtt_user" maxlength="80">
<label for="mqtt_password">Mot de passe MQTT</label><input id="mqtt_password" name="mqtt_password" type="password" maxlength="128" autocomplete="new-password">
<label class="line"><input type="checkbox" name="mqtt_forget_password"> Effacer le mot de passe MQTT enregistré</label>
<label for="mqtt_ca">Certificat public de l’autorité du broker TLS</label><textarea id="mqtt_ca" name="mqtt_ca" maxlength="2048" rows="3" spellcheck="false"></textarea>
<label class="line"><input type="checkbox" id="mqtt_legacy" name="mqtt_legacy"> Activer les topics historiques de cette station</label>
<label for="mqtt_data">Topic mesures</label><input id="mqtt_data" name="mqtt_data" maxlength="100">
<label for="mqtt_state">Topic état</label><input id="mqtt_state" name="mqtt_state" maxlength="100">
<label for="mqtt_command">Topic commande</label><input id="mqtt_command" name="mqtt_command" maxlength="100">
</fieldset>
<button type="button" id="reset">Oublier le Wi-Fi</button>
<p class="hint">L’association est conservée. Pour l’effacer, démarre en maintenant le bouton de l’appareil pendant 15 secondes, puis relâche-le. Révoque aussi l’accès dans SmartFarm.</p>
</details></form>
<noscript>Ouvre cette page dans un navigateur qui autorise JavaScript.</noscript>
</section></main>
<script>
const el = id => document.getElementById(id);
const wifi = el("wifi"), connect = el("connect");
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let savedNetwork = "", scanning = false, submitting = false;

function showStatus(message, error = false) {
  const status = el("status");
  status.textContent = message || "";
  status.hidden = !message;
  status.dataset.error = String(error);
}

async function readJson(path, options) {
  const response = await fetch(path, {cache:"no-store", redirect:"error", mode:"same-origin", ...options});
  return {ok:response.ok, status:response.status, data:await response.json()};
}

async function send(path, data = new URLSearchParams()) {
  // The SoftAP can reopen while a user is collecting the pairing code.
  // Retry only an explicit stale-session response, before any settings were applied.
  const body = data.toString();
  for (let attempt = 0; attempt < 2; attempt++) {
    const session = await readJson("/state");
    if (!session.ok || !session.data.nonce) throw Error();
    const result = await readJson(path, {
      method:"POST",
      headers:{
        "Content-Type":"application/x-www-form-urlencoded;charset=UTF-8",
        "X-SmartFarm-Nonce":session.data.nonce
      },
      body
    });
    if (result.status !== 409 || result.data.reason !== "portal_session_expired" || attempt === 1) return result;
  }
}

function refreshNetworks(networks) {
  const selected = wifi.value || savedNetwork;
  const names = [...new Set(networks.map(network => network.ssid))];
  if (savedNetwork && !names.includes(savedNetwork)) names.unshift(savedNetwork);
  wifi.replaceChildren(new Option("Choisir un réseau", ""));
  for (const name of names) wifi.add(new Option(name, name));
  if (names.includes(selected)) wifi.value = selected;
}

async function scanNetworks() {
  if (scanning || submitting) return;
  scanning = true;
  try {
    for (let attempt = 0; attempt < 12 && !submitting; attempt++) {
      const {data} = await readJson("/scan");
      if (submitting) return;
      if (!data.busy) {
        refreshNetworks(data.networks);
        if (!data.networks.length) showStatus("Aucun réseau repéré. Actualise la liste ou saisis son nom dans Configuration avancée.");
        return;
      }
      await wait(900);
    }
    if (!submitting) throw Error();
  } catch {
    if (submitting) return;
    refreshNetworks([]);
    showStatus("Recherche Wi-Fi indisponible. Tu peux saisir le nom du réseau dans Configuration avancée.", true);
  } finally {
    scanning = false;
    wifi.disabled = false;
  }
}

async function followConnection() {
  for (let attempt = 0; attempt < 65; attempt++) {
    await wait(1000);
    try {
      const {data} = await readJson("/state");
      showStatus(data.message, data.error);
      if (!data.busy) return data.done;
    } catch {
      // The SoftAP can briefly change channels when the ESP32 joins the chosen Wi-Fi.
    }
  }
  showStatus("La réponse a été interrompue. Reviens au réseau de configuration ou vérifie l’appareil dans SmartFarm.", true);
  return false;
}

el("form").onsubmit = async event => {
  event.preventDefault();
  if (submitting) return;
  const data = new URLSearchParams(new FormData(event.currentTarget));
  data.set("ssid", el("ssid").value || wifi.value);
  if (!data.get("ssid")) {
    showStatus("Choisis le réseau Wi-Fi de ton appareil.", true);
    wifi.focus();
    return;
  }
  submitting = connect.disabled = true;
  let done = false;
  try {
    const result = await send("/save", data);
    showStatus(result.data.message, !result.ok);
    if (result.ok) done = await followConnection();
    if (done) {
      el("password").value = "";
      el("code").value = "";
    }
  } catch {
    showStatus("La connexion au portail a été interrompue. Réessaie.", true);
  } finally {
    submitting = false;
    connect.disabled = done;
  }
};

el("mode").onchange = () => {
  const local = el("mode").value === "local";
  el("local-choice").hidden = !local;
  el("server").value = "";
  el("server").placeholder = local ? "Découverte automatique · port 8000" : "https://smartfarm.local:8443";
  el("mqtt_port").value = local ? 1883 : 8883;
  el("mqtt_host").value = local ? "192.168.20.191" : "";
  el("mqtt_user").value = el("mqtt_password").value = el("mqtt_ca").value = "";
  el("mqtt_enabled").checked = el("mqtt_legacy").checked = local;
};
el("scan").onclick = scanNetworks;
wifi.onchange = () => { el("ssid").value = ""; };
el("show").onchange = event => { el("password").type = event.target.checked ? "text" : "password"; };
el("file").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  if (file.size <= 4096) el("ca").value = await file.text();
  else showStatus("Ce fichier est trop volumineux. Demande le certificat SmartFarm à ton administrateur.", true);
};
el("reset").onclick = async () => {
  if (submitting || !confirm("Oublier les paramètres Wi-Fi de cet appareil ?")) return;
  try {
    const {ok, data} = await send("/wifi-reset");
    showStatus(data.message, !ok);
    if (ok) {
      savedNetwork = wifi.value = el("ssid").value = el("password").value = "";
      await scanNetworks();
    }
  } catch {
    showStatus("Reconnecte-toi au réseau de configuration SmartFarm.", true);
  }
};

(async () => {
  try {
    const {ok, data} = await readJson("/state");
    if (!ok || !data.nonce) throw Error();
    savedNetwork = data.ssid || "";
    el("device").textContent = data.id;
    el("code-hint").hidden = !data.associated;
    el("mode").value = data.mode || "secure";
    el("local-choice").hidden = data.mode !== "local";
    if (data.server) el("server").placeholder = data.server;
    for (const field of ["host", "port", "user", "data", "state", "command"]) {
      if (data.mqtt) el("mqtt_" + field).value = data.mqtt[field] ?? "";
    }
    el("mqtt_enabled").checked = !!data.mqtt?.enabled;
    el("mqtt_legacy").checked = !!data.mqtt?.legacy;
    submitting = !!data.busy;
    connect.disabled = !!(data.busy || data.done);
    if (data.busy || data.done) showStatus(data.message, data.error);
    if (data.busy) {
      connect.disabled = await followConnection();
      submitting = false;
    }
    if (!connect.disabled) await scanNetworks();
  } catch {
    showStatus("Reconnecte-toi au réseau de configuration SmartFarm.", true);
  }
})();
</script></body></html>)html";
