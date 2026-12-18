import { API_BASE } from "./config.js";

const el = (id) => document.getElementById(id);
const format = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 12 });
const dates = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Madrid" });
const colors = ["#237455", "#a05a2c", "#405aa4", "#8d477a"];
const choices = [
  ["ipc", "IPC e inflación", "¿Cómo ha evolucionado la inflación en España?"],
  ["epa", "Empleo y paro", "¿Cuál fue la tasa de paro en España en 2024?"],
  ["population", "Población", "Compara la población de Madrid y Cataluña en 2024"],
  ["housing", "Vivienda", "¿Cómo ha evolucionado el precio de la vivienda en España?"],
  ["wages", "Salarios", "¿Cuál fue el salario medio anual en España en 2023?"],
  ["pib", "PIB y crecimiento", "¿Cuánto creció el PIB en España?"],
  ["ipca", "Inflación armonizada", "¿Cómo ha evolucionado la inflación armonizada en España?"],
  ["tourism", "Turismo hotelero", "¿Cuántos viajeros hubo en hoteles en España?"],
  ["arrivals", "Llegadas de turistas", "¿Cuántos turistas llegaron a España?"],
  ["employed", "Ocupados", "¿Cuántos ocupados hay en España?"],
  ["active", "Activos", "¿Cuántos activos hay en España?"],
  ["births", "Nacimientos", "¿Cuántos nacimientos hubo en España en 2024?"],
  ["deaths", "Defunciones", "¿Cuántas defunciones hubo en España en 2024?"],
  ["life_expectancy", "Esperanza de vida", "¿Cuál es la esperanza de vida en España?"],
  ["vegetative", "Saldo vegetativo", "¿Cuál es el saldo vegetativo por mil habitantes en España?"],
];
const messages = {
  ambiguous: "Aclara la consulta", unsupported: "Fuera de la cobertura actual", no_data: "Sin datos",
  ine_error: "Error del INE", busy: "Servicio ocupado", rate_limited: "Límite de consultas",
  network: "Conexión no disponible",
};
const saved = new Map();
let current;
let chart;
let requestVersion = 0;
let mode = "query";
let currentPlan = null;
let planOverride = null;
const planHistory = [];
const submit = el("query").querySelector("button");

function node(tag, value) {
  const item = document.createElement(tag);
  item.textContent = value;
  return item;
}

function download(url, filename) {
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
}

function draw(result) {
  if (!window.echarts) {
    el("chart-error").hidden = false;
    el("png").disabled = true;
    return;
  }
  el("chart-error").hidden = true;
  el("png").disabled = false;
  chart ??= window.echarts.init(el("chart"));
  const periods = [...new Set(result.table.map((row) => row.period))].sort();
  const bar = result.chart.type === "bar";
  // Descripción accesible explícita con los valores reales: la que genera
  // ECharts por defecto incluye el índice de la categoría en el eje X, así
  // que para un solo periodo decía «the data for 2026-01-01 is 0, 33822»
  // aunque el valor real fuera 33.822. Con `label.description`, ECharts
  // usa este texto en vez de generar el suyo.
  const description = `${result.chart.title}. ${result.answer}`;
  chart.setOption({
    animation: false,
    aria: { enabled: true, label: { description } },
    color: colors,
    grid: { left: 18, right: 22, top: 38, bottom: 30, containLabel: true },
    tooltip: { trigger: "axis", renderMode: "richText", valueFormatter: (value) => value == null ? "—" : format.format(value) },
    legend: { top: 8, type: "scroll", textStyle: { color: "#354a40" } },
    xAxis: {
      type: "category", data: periods, axisLabel: { hideOverlap: true, color: "#52635a" },
      axisLine: { lineStyle: { color: "#9dad9f" } },
    },
    yAxis: {
      type: "value", scale: !bar, splitLine: { lineStyle: { color: "#e5ebe4" } },
      axisLabel: { color: "#52635a", formatter: (value) => format.format(value) + (result.table[0].unit === "%" ? " %" : "") },
    },
    series: result.series.map((series) => {
      const byPeriod = new Map(series.points.map((row) => [row.period, row.value]));
      return { name: series.name, type: result.chart.type, symbolSize: 7,
        itemStyle: bar ? { borderRadius: [4, 4, 0, 0] } : {},
        data: periods.map((period) => byPeriod.get(period) ?? null) };
    }),
  }, { notMerge: true });
  chart.resize();
}

function show(result, focus = false) {
  current = result;
  if (mode !== "verify") el("verification").hidden = true;
  const source = result.source;
  el("result").hidden = false;
  el("evidence").hidden = !source;
  el("result-tag").textContent = source ? (source.cached ? "Caché del INE" : "Consulta al INE") : "Consulta";
  el("retrieved").textContent = source ? dates.format(new Date(source.retrieved_at)) + " (Madrid)" : "";
  el("indicator").textContent = result.chart?.title ?? messages[result.status] ?? "Consulta";
  el("interpretation").hidden = !result.interpretation;
  el("interpretation").value = result.interpretation ?? "";
  el("answer").textContent = result.answer;
  el("action-status").textContent = "";
  el("warnings").hidden = !result.warnings?.length;
  el("warnings").replaceChildren(...(result.warnings ?? []).map((warning) => node("li", warning)));
  el("trace-box").hidden = !result.trace?.length;
  el("trace").replaceChildren(...(result.trace ?? []).map((step) =>
    node("li", `${step.tool} · ${step.duration_ms} ms · ${step.input} · ${step.output}`)));
  if (source) {
    const sourceRows = [
      ["Operación", source.operation], ["Tabla", source.table],
      ["Filtros", Object.entries(source.filters).map(([name, values]) => `${name} · ${values.join(", ")}`).join(" / ")],
      ["Periodo observado", source.period],
    ];
    if (source.status) sourceRows.push(["Estado de los datos", source.status]);
    if (source.table_updated) sourceRows.push(["Tabla actualizada por el INE", source.table_updated]);
    el("source-fields").replaceChildren(...sourceRows
      .flatMap(([label, value]) => [node("dt", label), node("dd", value)]));
    el("source-link").href = source.url;
    el("rows").replaceChildren(...result.table.map((row) => {
      const tr = node("tr", "");
      tr.append(...[row.territory, row.period, format.format(row.value), row.unit, row.status ?? "—"]
        .map((value) => node("td", value)));
      return tr;
    }));
    el("metrics").hidden = !result.calculations.length;
    const rowsById = new Map(result.table.map((row) => [row.id, row]));
    el("calculations").replaceChildren(...result.calculations.map((metric) => node("li",
      metric.kind === "ranking" ? `${metric.label} · ${metric.inputs.map((id) => rowsById.get(id).territory).join(" → ")}`
        : `${metric.label} · ${format.format(metric.value)} ${metric.unit}`)));
    el("chart").setAttribute("aria-label", result.chart.title + ". Los valores están disponibles en la tabla de datos.");
    draw(result);
  }
  if (result.plan) rememberPlan(result.plan);
  populatePlan();
  if (focus) el("indicator").focus();
}

function rememberPlan(plan) {
  if (currentPlan && JSON.stringify(currentPlan) !== JSON.stringify(plan)) planHistory.push(currentPlan);
  currentPlan = plan;
  localStorage.setItem("espana-en-datos-plan", JSON.stringify(plan));
}

function populatePlan() {
  el("plan-editor").hidden = !currentPlan;
  el("previous").disabled = !planHistory.length;
  if (!currentPlan) return;
  el("plan-territories").value = currentPlan.territories.join(", ");
  el("plan-level").value = currentPlan.territorial_level;
  el("plan-years").value = currentPlan.period.years.join(", ");
  el("plan-analysis").value = currentPlan.ranking ? "ranking" :
    currentPlan.analyses.includes("base_100") ? "base_100" : "series";
}

function showVerification(payload) {
  if (payload.result) show(payload.result, true);
  else show({ status: payload.status, answer: payload.explanation, warnings: [], trace: [] }, true);
  const box = el("verification");
  box.hidden = false;
  box.textContent = `${payload.verdict.replaceAll("_", " ")} · ${payload.explanation}`;
}

const resize = new ResizeObserver(() => {
  if (chart && !el("evidence").hidden) chart.resize();
});
resize.observe(el("chart"));

try {
  currentPlan = JSON.parse(localStorage.getItem("espana-en-datos-plan"));
} catch {
  currentPlan = null;
}

function highlight(id) {
  document.querySelectorAll(".pills button").forEach((btn) => btn.setAttribute("aria-pressed", String(btn.dataset.id === id)));
}

for (const [id, label, question] of choices) {
  const button = node("button", label);
  button.type = "button";
  button.dataset.id = id;
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", () => {
    el("question").value = question;
    highlight(id);
    if (saved.has(id)) {
      requestVersion++;
      el("pending").hidden = true;
      submit.disabled = false;
      currentPlan = null;
      show(saved.get(id), true);
    } else {
      el("query").requestSubmit();
    }
  });
  el("examples").append(button);
}

document.querySelectorAll("#modes button").forEach((button) => button.addEventListener("click", () => {
  mode = button.dataset.mode;
  document.querySelectorAll("#modes button").forEach((item) =>
    item.setAttribute("aria-selected", String(item === button)));
  el("question").placeholder = mode === "verify" ? "Ej. La tasa de paro fue del 12 % en España en 2025" :
    mode === "compare" ? "Ej. Compara el paro juvenil de España y Andalucía en 2025" :
    "Ej. ¿Cómo ha evolucionado la inflación en España?";
  submit.firstChild.textContent = mode === "verify" ? "Verificar " : mode === "compare" ? "Comparar " : "Consultar ";
}));

el("query").addEventListener("submit", async (event) => {
  event.preventDefault();
  highlight();
  const question = el("question").value.trim();
  if (question.length < 3) {
    el("question").focus();
    return;
  }
  const version = ++requestVersion;
  el("pending").hidden = false;
  el("pending").textContent = "Consultando el INE… Puedes seguir leyendo los ejemplos.";
  submit.disabled = true;
  try {
    const verifying = mode === "verify";
    const payload = verifying ? { claim: question } : {
      question, context: currentPlan, plan_override: planOverride,
    };
    planOverride = null;
    const response = await fetch(API_BASE + (verifying ? "/api/verify" : "/api/query"), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), signal: AbortSignal.timeout(105000),
    });
    if (!response.ok && response.status !== 429) throw new Error("api");
    const result = await response.json();
    if (version === requestVersion) {
      const source = (verifying ? result.result : result)?.source;
      if (source?.cached === false) {
        confirmedMcp = true;
        el("connection").textContent = "Servicio conectado al MCP del INE.";
      }
      verifying ? showVerification(result) : show(result, true);
    }
  } catch {
    if (version === requestVersion) show({ status: "network",
      answer: "El backend todavía no responde. Puedes consultar los ejemplos guardados." }, true);
  } finally {
    if (version === requestVersion) {
      submit.disabled = false;
      el("pending").hidden = true;
    }
  }
});

el("csv").addEventListener("click", () => {
  const csv = [["Territorio", "Periodo", "Valor", "Unidad", "Estado"], ...current.table.map((r) =>
    [r.territory, r.period, r.value, r.unit, r.status ?? ""])]
    .map((row) => row.map((field) => {
      let value = String(field);
      if (typeof field === "string" && /^[\s]*[=+@-]/.test(value)) value = "'" + value;
      return '"' + value.replaceAll('"', '""') + '"';
    }).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  download(url, "espana-en-datos.csv");
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

el("png").addEventListener("click", () => {
  download(chart.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: "#fff" }), "espana-en-datos.png");
});

el("print").addEventListener("click", () => window.print());

el("linkedin").addEventListener("click", async () => {
  if (!current?.source) return;
  const content = `${current.answer}\n\nConsulta verificada con España en datos. ` +
    `Fuente: INE, ${current.source.table}. Periodo: ${current.source.period}.\n${current.source.url}`;
  try {
    await navigator.clipboard.writeText(content);
    el("action-status").textContent = "Borrador de LinkedIn copiado para revisión.";
  } catch {
    el("action-status").textContent = "No se pudo copiar el borrador.";
  }
});

el("apply-plan").addEventListener("click", () => {
  if (!currentPlan) return;
  const territories = el("plan-territories").value.split(",").map((value) => value.trim()).filter(Boolean);
  const years = el("plan-years").value.split(",").map((value) => Number(value.trim())).filter(Number.isInteger);
  const analysis = el("plan-analysis").value;
  const analyses = [...new Set([...currentPlan.analyses.filter((item) => !["ranking", "base_100"].includes(item)), analysis])];
  planOverride = { ...currentPlan, territories, territorial_level: el("plan-level").value,
    ranking: analysis === "ranking", comparison: territories.length > 1 || currentPlan.comparison,
    analyses, period: { ...currentPlan.period, years } };
  el("query").requestSubmit();
});

el("previous").addEventListener("click", () => {
  if (!planHistory.length) return;
  planOverride = planHistory.pop();
  el("query").requestSubmit();
});

el("reset").addEventListener("click", () => {
  currentPlan = null;
  planHistory.length = 0;
  localStorage.removeItem("espana-en-datos-plan");
  el("question").value = "";
  el("result").hidden = true;
  populatePlan();
  el("question").focus();
});

el("copy").addEventListener("click", async () => {
  const s = current.source;
  const content = `${current.answer}\n\nFuente: INE · ${s.table}\n${s.url}\nConsulta: ${dates.format(new Date(s.retrieved_at))} (Madrid)${s.cached ? " · caché" : ""}`;
  try {
    await navigator.clipboard.writeText(content);
    el("action-status").textContent = "Resumen copiado.";
  } catch {
    el("action-status").textContent = "El navegador no ha permitido copiar el resumen.";
  }
});

let confirmedMcp = false;

async function warmup() {
  el("connection").textContent = "Despertando el servicio gratuito…";
  let backendResponded = false;
  for (let attempt = 0; attempt < 7 && !confirmedMcp; attempt++) {
    try {
      const response = await fetch(API_BASE + "/health", { signal: AbortSignal.timeout(20000), cache: "no-store" });
      if (!response.ok) throw new Error("health");
      const health = await response.json();
      if (confirmedMcp) return;
      backendResponded = true;
      if (health.mcp === "ready") {
        el("connection").textContent = "Servicio conectado al MCP del INE.";
        return;
      }
      el("connection").textContent = "Backend activo. Comprobando el MCP del INE…";
    } catch {
      // A cold Render instance can time out before it responds to the probe.
    }
    if (attempt < 6 && !confirmedMcp) await new Promise((resolve) => setTimeout(resolve, backendResponded ? 12000 : 4000));
  }
  if (!confirmedMcp) {
    el("connection").textContent = backendResponded
      ? "Backend activo. El proceso MCP del INE no está disponible."
      : "El servicio no responde. Los ejemplos guardados siguen disponibles.";
  }
}

warmup();
fetch("./examples.json").then((response) => response.json()).then((items) => {
  items.forEach((item) => saved.set(item.id, item.result));
  if (!current && !requestVersion && items.length) {
    highlight(items[0].id);
    show(items[0].result);
  }
}).catch(() => {});
