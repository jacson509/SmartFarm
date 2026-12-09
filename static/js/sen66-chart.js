(() => {
  const canvas = document.querySelector("#sen66-chart");
  if (!canvas) return;
  const observations = JSON.parse(document.querySelector("#sen66-chart-data").textContent);
  const values = observations.map((point) => point[1]).filter((value) => value !== null);
  if (!values.length) {
    canvas.hidden = true;
    document.querySelector("#chart-empty").hidden = false;
    return;
  }

  const context = canvas.getContext("2d");
  const number = new Intl.NumberFormat("fr-CA", {maximumFractionDigits: 2});
  const span = Date.parse(observations.at(-1)[0]) - Date.parse(observations[0][0]);
  const date = new Intl.DateTimeFormat("fr-CA", {
    timeZone: "America/Halifax", hour: "2-digit", minute: "2-digit",
    ...(span < 3600000 ? {second: "2-digit"} : {month: "short", day: "numeric"}),
  });
  const minimum = Math.min(...values);
  const maximum = Math.max(...values);
  const padding = Math.max((maximum - minimum) * 0.12, 0.1);

  function draw() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const scale = window.devicePixelRatio || 1;
    canvas.width = width * scale;
    canvas.height = height * scale;
    context.scale(scale, scale);
    const left = 57;
    const right = width - 15;
    const top = 12;
    const bottom = height - 33;
    const range = maximum - minimum + padding * 2;
    const x = (i) => left + i * (right - left) / (observations.length - 1);
    const y = (value) => bottom - (value - minimum + padding) * (bottom - top) / range;
    context.font = "12px system-ui";
    context.fillStyle = "#4b6255";
    context.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
      const value = minimum - padding + range * i / 4;
      const lineY = y(value);
      context.strokeStyle = "#e1e8de";
      context.beginPath();
      context.moveTo(left, lineY);
      context.lineTo(right, lineY);
      context.stroke();
      context.fillText(number.format(value), left - 7, lineY + 4);
    }
    const labels = Math.min(observations.length - 1, width < 480 ? 1 : 4);
    for (let i = 0; i <= labels; i++) {
      const index = Math.round((observations.length - 1) * i / labels);
      context.textAlign = i === 0 ? "left" : i === labels ? "right" : "center";
      context.fillText(date.format(new Date(observations[index][0])), x(index), height - 9);
    }
    context.strokeStyle = "#24744f";
    context.fillStyle = "#24744f";
    context.lineWidth = 2;
    observations.forEach(([, value], i) => {
      if (value === null) return;
      const previous = i > 0 ? observations[i - 1][1] : null;
      if (previous !== null) {
        context.beginPath();
        context.moveTo(x(i - 1), y(previous));
        context.lineTo(x(i), y(value));
        context.stroke();
      }
      context.beginPath();
      context.arc(x(i), y(value), 2.2, 0, 2 * Math.PI);
      context.fill();
    });
  }

  new ResizeObserver(draw).observe(canvas);
})();
