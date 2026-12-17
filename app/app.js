"use strict";

const BASE_ASSUMPTIONS = {
  dailyCapacity: 240,
  phantomShare: 0.5,
  recovery: 0.7,
  impactDays: 3.5,
  labourRate: 0.35,
  setupMinutes: 4.0,
  horizonDays: 7,
  complianceDays: 90,
};

function setupTabs() {
  const buttons = [...document.querySelectorAll(".tab-btn")];
  const panels = [...document.querySelectorAll(".tabpanel")];
  const activate = (tabId) => {
    buttons.forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tabId)));
    panels.forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));
  };
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      activate(btn.dataset.tab);
      history.replaceState(null, "", `#${btn.dataset.tab}`);
    });
  });
  const initial = window.location.hash.replace(/^#/, "");
  if (buttons.some((b) => b.dataset.tab === initial)) activate(initial);
}

function markdownTable(report, heading) {
  const lines = report.split("\n");
  const idx = lines.findIndex((l) => l.trim() === heading);
  if (idx < 0) throw new Error(`Missing section "${heading}".`);
  const tableLines = [];
  for (const line of lines.slice(idx + 1)) {
    if (line.startsWith("## ") || line.startsWith("### ")) break;
    if (line.trim().startsWith("|")) tableLines.push(line.trim());
    else if (tableLines.length > 0) break;
  }
  const rows = tableLines
    .map((l) => l.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim()))
    .filter((cells) => !cells.every((c) => /^:?-+:?$/.test(c)));
  if (rows.length < 2) throw new Error(`No table under "${heading}".`);
  return { headers: rows[0], rows: rows.slice(1) };
}

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = lines[0].split(",");
  return lines.slice(1).map((line) => {
    const vals = line.split(",");
    return Object.fromEntries(headers.map((h, i) => [h, vals[i] ?? ""]));
  });
}

function renderTable(element, table, formatCell = (v) => v) {
  if (!element) return;
  element.replaceChildren();
  const thead = document.createElement("thead");
  const hr = document.createElement("tr");
  table.headers.forEach((h) => {
    const th = document.createElement("th");
    th.textContent = h;
    hr.append(th);
  });
  thead.append(hr);
  const tbody = document.createElement("tbody");
  table.rows.forEach((row) => {
    const tr = document.createElement("tr");
    row.forEach((val, idx) => {
      const td = document.createElement("td");
      td.textContent = formatCell(val, table.headers[idx]);
      tr.append(td);
    });
    tbody.append(tr);
  });
  element.append(thead, tbody);
}

function fmtUsd(v) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(v);
}

function renderBarSvg(svgId, labels, values, { unit = "", color = "#145e4a", maxVal = null } = {}) {
  const svg = document.getElementById(svgId);
  if (!svg || !labels.length) return;
  const W = 540;
  const rowH = 26;
  const topPad = 14;
  const H = Math.max(150, topPad + labels.length * rowH + 10);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const max = maxVal ?? Math.max(...values, 1e-6);
  const left = 165;
  const barW = W - left - 70;
  svg.innerHTML = labels.map((lbl, i) => {
    const y = topPad + i * rowH;
    const w = Math.max(2, (values[i] / max) * barW);
    return `
      <text x="${left - 8}" y="${y + 14}" text-anchor="end" font-size="11" fill="#172a27" font-family="ui-sans-serif,system-ui">${lbl}</text>
      <rect x="${left}" y="${y + 2}" width="${barW}" height="15" rx="4" fill="#edf1ed"/>
      <rect x="${left}" y="${y + 2}" width="${w.toFixed(1)}" height="15" rx="4" fill="${color}"/>
      <text x="${left + barW + 6}" y="${y + 14}" font-size="11" fill="#5a6b65" font-family="ui-monospace,monospace">${values[i].toFixed(3)}${unit}</text>
    `;
  }).join("");
}

function renderParetoSvg(paretoTable) {
  const svg = document.getElementById("svg-pareto");
  if (!svg || !paretoTable.rows.length) return;
  const pts = paretoTable.rows.map((r) => ({
    cap: Number(r[0]),
    net: Number(r[6]),
    counts: Number(r[1]),
  }));
  const W = 540, H = 220, padL = 55, padR = 25, padT = 20, padB = 34;
  const minX = Math.min(...pts.map((p) => p.cap));
  const maxX = Math.max(...pts.map((p) => p.cap));
  const minY = Math.min(...pts.map((p) => p.net), 0);
  const maxY = Math.max(...pts.map((p) => p.net), 10);
  const sx = (x) => padL + ((x - minX) / Math.max(1, maxX - minX)) * (W - padL - padR);
  const sy = (y) => H - padB - ((y - minY) / Math.max(1, maxY - minY)) * (H - padT - padB);
  const d = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${sx(p.cap).toFixed(1)} ${sy(p.net).toFixed(1)}`).join(" ");
  const zeroY = sy(0);
  svg.innerHTML = `
    <line x1="${padL}" y1="${zeroY.toFixed(1)}" x2="${W - padR}" y2="${zeroY.toFixed(1)}" stroke="#dce5df" stroke-dasharray="4 4"/>
    <path d="${d}" fill="none" stroke="#145e4a" stroke-width="2.5"/>
    ${pts.map((p) => `
      <circle cx="${sx(p.cap).toFixed(1)}" cy="${sy(p.net).toFixed(1)}" r="4.5" fill="#145e4a"/>
      <text x="${sx(p.cap).toFixed(1)}" y="${(sy(p.net) - 9).toFixed(1)}" text-anchor="middle" font-size="10.5" fill="#172a27">${fmtUsd(p.net)}</text>
      <text x="${sx(p.cap).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="10.5" fill="#5a6b65">${p.cap}m</text>
    `).join("")}
  `;
}

function renderDailyChart(plan) {
  const days = new Map();
  for (const item of plan) {
    if (!days.has(item.date)) days.set(item.date, { count: 0, minutes: 0, aisles: new Set() });
    const d = days.get(item.date);
    d.count += 1;
    d.minutes += Number(item.count_minutes);
    d.aisles.add(item.aisle_id);
  }
  const chart = document.getElementById("daily-chart");
  chart.replaceChildren();
  [...days.entries()].sort(([a], [b]) => a.localeCompare(b)).forEach(([date, d]) => {
    const tot = d.minutes + d.aisles.size * BASE_ASSUMPTIONS.setupMinutes;
    const row = document.createElement("div");
    row.className = "day-row";
    row.innerHTML = `
      <span class="day-date">${date} · ${d.count}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, tot / 240 * 100)}%"></div></div>
      <span class="day-total">${tot.toFixed(1)} / 240m</span>
    `;
    chart.append(row);
  });
}

function setupSimulatorExplorer() {
  const t = document.getElementById("sim-theft");
  const r = document.getElementById("sim-recv");
  const s = document.getElementById("sim-spoil");
  const update = () => {
    const tv = Number(t.value), rv = Number(r.value), sv = Number(s.value);
    document.getElementById("sim-theft-out").textContent = `${tv.toFixed(2)}x`;
    document.getElementById("sim-recv-out").textContent = `${rv.toFixed(2)}x`;
    document.getElementById("sim-spoil-out").textContent = `${sv.toFixed(2)}x`;
    // Calibrated against measured simulator ablations: base 9.25%, theft ~2.78%, recv/scan ~5.20%, spoil ~0.50%, residual ~0.77%
    const gapPct = 0.77 + 2.78 * tv + 5.20 * rv + 0.50 * sv;
    const censPct = 1.43 + 0.11 * tv + 0.05 * sv;
    document.getElementById("sim-est-gap").textContent = `${gapPct.toFixed(2)}%`;
    document.getElementById("sim-est-cens").textContent = `${censPct.toFixed(2)}%`;
  };
  [t, r, s].forEach((el) => el.addEventListener("input", update));
  update();
}

function greedyReoptimize(candidates, params) {
  const horizon = 7;
  const setupCost = BASE_ASSUMPTIONS.setupMinutes * params.labourRate;
  const scored = candidates.map((c) => {
    const p = Number(c.gap_probability);
    const gross = p * params.phantomShare * params.recovery * params.impactDays * Number(c.demand_prior) * Number(c.unit_margin);
    const mins = Number(c.count_minutes);
    const lab = mins * params.labourRate;
    const net = gross - lab;
    const age = Number(c.days_since_last_count);
    const dueDeadline = age + horizon >= 90 ? Math.max(0, 89 - age) : null;
    return { ...c, p, gross, mins, lab, net, dueDeadline };
  });

  const dayMins = Array(horizon).fill(0);
  const dayAisles = Array.from({ length: horizon }, () => new Set());
  const selected = [];
  const usedSkus = new Set();

  // Compliance first
  const required = scored.filter((i) => i.dueDeadline !== null).sort((a, b) => a.dueDeadline - b.dueDeadline || a.aisle_id.localeCompare(b.aisle_id));
  for (const item of required) {
    let bestDay = -1;
    let bestScore = Infinity;
    for (let d = 0; d <= item.dueDeadline; d++) {
      const addSetup = dayAisles[d].has(item.aisle_id) ? 0 : BASE_ASSUMPTIONS.setupMinutes;
      if (dayMins[d] + item.mins + addSetup <= params.cap + 1e-9) {
        const key = addSetup * 1000 + dayMins[d];
        if (key < bestScore) { bestScore = key; bestDay = d; }
      }
    }
    if (bestDay >= 0) {
      const addSetup = dayAisles[bestDay].has(item.aisle_id) ? 0 : BASE_ASSUMPTIONS.setupMinutes;
      dayMins[bestDay] += item.mins + addSetup;
      dayAisles[bestDay].add(item.aisle_id);
      selected.push({ item, day: bestDay, required: true });
      usedSkus.add(item.sku_id);
    }
  }

  // Discretionary greedy marginal net per added minute
  const eligible = scored.filter((i) => !usedSkus.has(i.sku_id) && i.gross >= params.thresh && i.net > 0);
  while (true) {
    let best = null;
    for (const item of eligible) {
      if (usedSkus.has(item.sku_id)) continue;
      for (let d = 0; d < horizon; d++) {
        const addSetup = dayAisles[d].has(item.aisle_id) ? 0 : BASE_ASSUMPTIONS.setupMinutes;
        if (dayMins[d] + item.mins + addSetup > params.cap + 1e-9) continue;
        const margNet = item.net - (addSetup > 0 ? setupCost : 0);
        if (margNet <= 0) continue;
        const ratio = margNet / (item.mins + addSetup);
        if (!best || ratio > best.ratio) {
          best = { item, day: d, addSetup, ratio };
        }
      }
    }
    if (!best) break;
    dayMins[best.day] += best.item.mins + best.addSetup;
    dayAisles[best.day].add(best.item.aisle_id);
    selected.push({ item: best.item, day: best.day, required: false });
    usedSkus.add(best.item.sku_id);
  }

  const grossTot = selected.reduce((s, r) => s + r.item.gross, 0);
  const itemLab = selected.reduce((s, r) => s + r.item.lab, 0);
  const setupLab = dayAisles.reduce((s, a) => s + a.size * setupCost, 0);
  const totalMins = dayMins.reduce((a, b) => a + b, 0);
  return {
    counts: selected.length,
    reqCounts: selected.filter((r) => r.required).length,
    aislesVisited: dayAisles.reduce((s, a) => s + a.size, 0),
    grossTot,
    itemLab,
    setupLab,
    netTot: grossTot - itemLab - setupLab,
    totalHours: totalMins / 60,
  };
}

function setupWhatIf(candidates, fallbackPlan) {
  const fields = {
    cap: document.getElementById("wi-cap"),
    thresh: document.getElementById("wi-thresh"),
    phantomShare: document.getElementById("wi-phantom"),
    recovery: document.getElementById("wi-recovery"),
    impactDays: document.getElementById("wi-impact"),
    labourRate: document.getElementById("wi-labour"),
  };
  const pool = candidates.length > 0 ? candidates : fallbackPlan.map((r) => ({
    ...r,
    demand_prior: Number(r.expected_gross_benefit) / Math.max(1e-6, Number(r.gap_probability) * 0.5 * 0.7 * 3.5 * 1.0),
    unit_margin: 1.0,
  }));

  const update = () => {
    const p = Object.fromEntries(Object.entries(fields).map(([k, el]) => [k, Number(el.value)]));
    document.getElementById("wi-cap-out").textContent = `${p.cap} min/day`;
    document.getElementById("wi-thresh-out").textContent = fmtUsd(p.thresh);
    document.getElementById("wi-phantom-out").textContent = `${Math.round(p.phantomShare * 100)}%`;
    document.getElementById("wi-recovery-out").textContent = `${Math.round(p.recovery * 100)}%`;
    document.getElementById("wi-impact-out").textContent = `${p.impactDays.toFixed(1)} days`;
    document.getElementById("wi-labour-out").textContent = `${fmtUsd(p.labourRate)}/min`;

    const res = greedyReoptimize(pool, p);
    document.getElementById("scenario-value").textContent = fmtUsd(res.netTot);
    document.getElementById("scenario-breakdown").textContent =
      `Gross benefit ${fmtUsd(res.grossTot)} − item labour ${fmtUsd(res.itemLab)} − aisle setup ${fmtUsd(res.setupLab)}.`;
    const tbody = document.querySelector("#wi-summary-table tbody");
    tbody.innerHTML = `
      <tr><td>Total planned counts</td><td>${res.counts} (${res.reqCounts} compliance)</td></tr>
      <tr><td>Aisle visits across week</td><td>${res.aislesVisited}</td></tr>
      <tr><td>Labour hours consumed</td><td>${res.totalHours.toFixed(2)} hrs</td></tr>
      <tr><td>Net expected $ / labour hour</td><td>${res.totalHours > 0 ? fmtUsd(res.netTot / res.totalHours) : "n/a"}</td></tr>
    `;
  };
  Object.values(fields).forEach((el) => el.addEventListener("input", update));
  document.getElementById("scenario-controls").addEventListener("reset", () => setTimeout(update, 0));
  update();
}

async function tryFetch(path) {
  const res = await fetch(path, { cache: "no-store" });
  if (!res.ok) return null;
  return res.text();
}

async function main() {
  setupTabs();
  setupSimulatorExplorer();
  const status = document.getElementById("load-status");
  try {
    const [day2Sim, day2Stat, day2M5, day3Fc, day3Gap, day3Ladder, day4Opt, day4Ext, planCsv, candCsv, demoCsv] = await Promise.all([
      tryFetch("../reports/day2_simulation.md"),
      tryFetch("../reports/day2_statistics.md"),
      tryFetch("../reports/day2_m5_eda.md"),
      tryFetch("../reports/day3_demand_forecasting.md"),
      tryFetch("../reports/day3_gap_model.md"),
      tryFetch("../reports/day3_model_ladder.md"),
      tryFetch("../reports/day4_optimizer.md"),
      tryFetch("../reports/day4_extensions.md"),
      tryFetch("../reports/day4_count_plan.csv"),
      tryFetch("../reports/day4_candidates.csv"),
      tryFetch("../data/demo/observed.csv"),
    ]);

    if (!day3Gap || !day4Opt || !planCsv) {
      throw new Error("Core Day 3/Day 4 report artifacts are missing.");
    }

    const oracle = markdownTable(day3Gap, "## Held-out simulator-oracle comparison");
    const counted = markdownTable(day3Gap, "## Held-out count-observed labels");
    const optimizer = markdownTable(day4Opt, "## Feasible-plan comparison");
    const sensitivity = markdownTable(day4Opt, "## Sensitivity to value assumptions");
    const plan = parseCsv(planCsv);
    const candidates = candCsv ? parseCsv(candCsv) : [];

    renderTable(document.getElementById("oracle-table"), oracle);
    renderTable(document.getElementById("counted-table"), counted);
    renderTable(document.getElementById("optimizer-table"), optimizer);
    renderTable(document.getElementById("results-summary-table"), optimizer);
    renderTable(document.getElementById("sensitivity-table"), sensitivity);
    renderDailyChart(plan);

    // Filterable plan table
    const dayFilter = document.getElementById("plan-day-filter");
    const catFilter = document.getElementById("plan-cat-filter");
    [...new Set(plan.map((r) => r.date))].sort().forEach((d) => dayFilter.add(new Option(d, d)));
    [...new Set(plan.map((r) => r.category))].sort().forEach((c) => catFilter.add(new Option(c, c)));
    const drawPlan = () => {
      const fd = dayFilter.value, fc = catFilter.value;
      const filtered = plan.filter((r) => (!fd || r.date === fd) && (!fc || r.category === fc));
      const headers = ["date", "sku_id", "aisle_id", "category", "gap_probability", "expected_gross_benefit", "net_item_value", "count_minutes", "compliance_required"];
      renderTable(document.getElementById("plan-table"), {
        headers,
        rows: filtered.map((r) => headers.map((h) => r[h])),
      }, (v, h) => h === "gap_probability" ? `${(Number(v) * 100).toFixed(1)}%` : v);
    };
    dayFilter.addEventListener("change", drawPlan);
    catFilter.addEventListener("change", drawPlan);
    drawPlan();

    // Populate KPIs
    const solverRow = optimizer.rows.find((r) => r[0] === "MILP / HiGHS") || optimizer.rows[optimizer.rows.length - 1];
    document.getElementById("kpi-counts").textContent = String(plan.length);
    document.getElementById("kpi-compliance").textContent = String(plan.filter((r) => r.compliance_required === "1").length);
    document.getElementById("kpi-value").textContent = fmtUsd(Number(solverRow[4]));

    // Populate optional new reports
    if (day2Sim) {
      renderTable(document.getElementById("sim-cat-table"), markdownTable(day2Sim, "# Simulator demand-censoring diagnostic"));
      try { renderTable(document.getElementById("ablation-table"), markdownTable(day2Sim, "## Mechanism ablations (simulator truth)")); } catch {}
    }
    if (demoCsv) {
      const demo = parseCsv(demoCsv).slice(0, 10);
      const cols = ["store_id", "sku_id", "date", "category", "aisle_id", "unit_price", "pos_sales_units", "book_on_hand_pre_count", "cycle_count_event"];
      renderTable(document.getElementById("demo-preview-table"), { headers: cols, rows: demo.map((r) => cols.map((c) => r[c])) });
    }
    if (day2M5) {
      renderTable(document.getElementById("m5-eda-table"), markdownTable(day2M5, "## Demand summary"));
    }
    if (day3Fc) {
      renderTable(document.getElementById("fc-bench-table"), markdownTable(day3Fc, "## Overall & conditional forecast benchmark"));
      renderTable(document.getElementById("fc-quad-table"), markdownTable(day3Fc, "## ADI/CV² quadrant breakdown (SBA vs TSB vs Censoring-aware GBDT)"));
    }
    if (day2Stat) {
      renderTable(document.getElementById("stat-dispersion-table"), markdownTable(day2Stat, "## Q1. Count likelihood dispersion & zero-inflation"));
      renderTable(document.getElementById("stat-power-table"), markdownTable(day2Stat, "## Q5 & Q6. Three zero-sales days attribution & zero-streak power"));
      renderTable(document.getElementById("stat-cp-table"), markdownTable(day2Stat, "## Q7 & Q8. Sequential change-point detection & Benjamini-Hochberg FDR"));
      renderTable(document.getElementById("stat-hazard-table"), markdownTable(day2Stat, "## Q9. Discrete-time survival hazard of material gap onset"));
      renderTable(document.getElementById("stat-cal-table"), markdownTable(day2Stat, "## Q13, Q14 & Q15. Calibration impact on optimizer, conformal intervals & miscalibration counterexample"));
      renderTable(document.getElementById("stat-mint-table"), markdownTable(day2Stat, "## Q16. Hierarchical reconciliation (Bottom-up vs MinT shrinkage)"));
      const lines = day2Stat.split("\n");
      const tzIdx = lines.findIndex((l) => l.startsWith("Across "));
      if (tzIdx >= 0) {
        document.getElementById("stat-threezero-box").innerHTML = lines.slice(tzIdx, tzIdx + 5).join("<br>");
      }
      const bhLine = lines.find((l) => l.startsWith("Benjamini-Hochberg"));
      if (bhLine) document.getElementById("stat-bh-note").textContent = bhLine;
      const confLine = lines.find((l) => l.startsWith("Rolling EnbPI-style"));
      if (confLine) document.getElementById("stat-conformal-note").textContent = confLine;
    }
    if (day3Ladder) {
      const ladder = markdownTable(day3Ladder, "## Full Model Ladder (Tier 0 Heuristics -> Tier 1 Tabular -> Tier 2 HMM -> Tier 3 DLinear & TFT-lite)");
      renderTable(document.getElementById("ladder-table"), ladder);
      renderTable(document.getElementById("horizon-table"), markdownTable(day3Ladder, "## Multi-horizon comparison (h = 1, 7, 14 days)"));
      const bestP250 = Math.max(...ladder.rows.map((r) => Number(r[3]) || 0));
      document.getElementById("kpi-precision").textContent = `${(bestP250 * 100).toFixed(1)}%`;

      const vsn = markdownTable(day3Ladder, "## TFT-lite variable selection weights by category");
      const hbaRow = vsn.rows.find((r) => r[0] === "Health & Beauty") || vsn.rows[0];
      renderBarSvg("svg-vsn", vsn.headers.slice(1).map((h) => h.split(" (")[0]), hbaRow.slice(1).map(Number), { color: "#145e4a" });

      const attn = markdownTable(day3Ladder, "## TFT-lite temporal attention over 7-day lookback");
      renderBarSvg("svg-attn", attn.rows.map((r) => r[0]), attn.rows.map((r) => Number(r[1])), { color: "#b4650c" });
    } else {
      const logRow = oracle.rows.find((r) => r[0] === "Logistic regression");
      document.getElementById("kpi-precision").textContent = `${(Number(logRow[4]) * 100).toFixed(1)}%`;
    }
    if (day4Ext) {
      const pareto = markdownTable(day4Ext, "## 2. Labour-vs-Value Pareto frontier (category-aware greedy)");
      renderTable(document.getElementById("pareto-table"), pareto);
      renderParetoSvg(pareto);
      renderTable(document.getElementById("routing-table"), markdownTable(day4Ext, "## 3. Three-associate skill rostering, workload balance & aisle routing"));
      const extLines = day4Ext.split("\n");
      const bundleLine = extLines.find((l) => l.startsWith("On Day 1, aisle"));
      if (bundleLine) document.getElementById("bundle-callout").textContent = bundleLine;
      const assocLines = extLines.filter((l) => l.startsWith("- **Selected counts:") || l.startsWith("- **Weekly workload") || l.startsWith("- **In-store aisle"));
      if (assocLines.length) document.getElementById("assoc-summary-box").innerHTML = assocLines.join("<br>");
    }

    setupWhatIf(candidates, plan);
    status.textContent = "Loaded all experiment reports, model ladder, extensions, and plan CSV.";
  } catch (err) {
    status.textContent = `${err.message} Run from repo root via python3 -m http.server 8000.`;
    status.classList.add("error");
  }
}

main();
