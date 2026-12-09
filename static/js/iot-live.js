(() => {
  const region = document.querySelector("#live-region");
  if (!region) return;
  const feedback = document.querySelector("#relay-feedback");
  let busy = false;

  async function refresh() {
    try {
      const response = await fetch(region.dataset.refreshUrl, {cache: "no-store"});
      if (!response.ok || busy) return;
      const fragment = document.createElement("template");
      fragment.innerHTML = await response.text();
      if (busy) return;
      const focusedButton = document.activeElement.closest("[data-relay-command] button");
      const matchingButton = focusedButton && [...fragment.content.querySelectorAll("[data-relay-command] button")]
        .find((button) => button.value === focusedButton.value && button.closest("form").getAttribute("action") === focusedButton.form.getAttribute("action"));
      const count = fragment.content.querySelector("[data-connected-sensors]");
      const target = document.querySelector("#connected-sensors");
      if (target && count) target.textContent = count.dataset.connectedSensors;
      region.replaceChildren(fragment.content);
      matchingButton?.focus({preventScroll: true});
    } catch {
      // Keep the last rendered values during transient network failures.
    }
  }

  region.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("[data-relay-command]")) return;
    event.preventDefault();
    if (busy || !event.submitter) return;
    const command = event.submitter.value;
    const csrfToken = form.elements.csrfmiddlewaretoken.value;
    const buttons = [...form.querySelectorAll("button")];
    buttons.forEach((button) => { button.disabled = true; });
    busy = true;
    feedback.textContent = "Transmission de la demande…";
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
        body: JSON.stringify({command}),
      });
      const result = await response.json();
      feedback.textContent = response.ok
        ? `Demande ${result.command} enregistrée. Le statut est affiché sur la carte du relais.`
        : result.detail || "La demande a été refusée.";
    } catch {
      feedback.textContent = "Réponse indisponible. Consultez le statut de la dernière commande.";
    } finally {
      buttons.forEach((button) => { button.disabled = false; });
      busy = false;
      await refresh();
    }
  });

  setInterval(() => { if (!document.hidden && !busy) refresh(); }, 3000);
})();
