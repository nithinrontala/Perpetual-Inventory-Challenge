"use strict";

const BASE_ASSUMPTIONS = {
  phantomShare: 0.5,
  recovery: 0.7,
  impactDays: 3.5,
  labourRate: 0.35,
  setupMinutes: 4,
  dailyCapacity: 240,
};

function markdownTable(report, heading) {
  const lines = report.split("\n");
  const headingIndex = lines.findIndex((line) => line.trim() === heading);
  if (headingIndex < 0) {
    throw new Error(`Could not find report section "${heading}".`);
  }

  const tableLines = [];
  for (const line of lines.slice(headingIndex + 1)) {
    if (line.startsWith("## ")) break;
    if (line.trim().startsWith("|")) tableLines.push(line.trim());
    else if (tableLines.length > 0) break;
  }
  const rows = tableLines
    .map((line) => line.replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim()))
    .filter((cells) => !cells.every((cell) => /^:?-+:?$/.test(cell)));
  if (rows.length < 2) {
    throw new Error(`No table found under "${heading}".`);
  }
  return { headers: rows[0], rows: rows.slice(1) };
}

function parseCsv(text) {
  const records = [];
  let record = [];
  let field = "";
  let quoted = false;

  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        field += character;
      }
    } else if (character === '"') {
      quoted = true;
    } else if (character === ",") {
      record.push(field);
      field = "";
    } else if (character === "\n") {
      record.push(field.replace(/\r$/, ""));
      if (record.some((value) => value !== "")) records.push(record);
      record = [];
      field = "";
    } else {
      field += character;
    }
  }
  if (quoted) throw new Error("The selected-plan CSV has an unclosed quoted field.");
  if (field !== "" || record.length > 0) {
    record.push(field.replace(/\r$/, ""));
    if (record.some((value) => value !== "")) records.push(record);
  }
  if (records.length < 2) throw new Error("The selected-plan CSV is empty.");

  const headers = records[0];
  return records.slice(1).map((values) => {
    if (values.length !== headers.length) {
      throw new Error("A selected-plan CSV row has a different number of columns than its header.");
    }
    return Object.fromEntries(headers.map((header, index) => [header, values[index]]));
  });
}

function renderTable(element, table, formatCell = (value) => value) {
  element.replaceChildren();
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (const name of table.headers) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = name;
    headerRow.append(cell);
  }
  head.append(headerRow);
  const body = document.createElement("tbody");
  for (const row of table.rows) {
    const tableRow = document.createElement("tr");
    row.forEach((value, index) => {
      const cell = document.createElement("td");
      cell.textContent = formatCell(value, table.headers[index]);
      tableRow.append(cell);
    });
    body.append(tableRow);
  }
  element.append(head, body);
}

function formatCurrency(value) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

function roundToCents(value) {
  const cents = value * 100;
  const lower = Math.floor(cents);
  const fraction = cents - lower;
  if (Math.abs(fraction - 0.5) < 1e-8) {
    return (lower % 2 === 0 ? lower : lower + 1) / 100;
  }
  return Math.round(cents) / 100;
}

function getNumeric(item, field) {
  const value = Number(item[field]);
  if (!Number.isFinite(value)) throw new Error(`Invalid numeric value in selected-plan column "${field}".`);
  return value;
}

function makePlanMetrics(plan, assumptions) {
  const gross = plan.reduce((total, item) => total + getNumeric(item, "expected_gross_benefit"), 0);
  const itemLabour = plan.reduce((total, item) => {
    const itemCost = assumptions.labourRate === BASE_ASSUMPTIONS.labourRate
      ? getNumeric(item, "item_labour_cost")
      : getNumeric(item, "count_minutes") * assumptions.labourRate;
    return total + roundToCents(itemCost);
  }, 0);
  const aislesByDate = new Map();
  for (const item of plan) {
    if (!aislesByDate.has(item.date)) aislesByDate.set(item.date, new Set());
    aislesByDate.get(item.date).add(item.aisle_id);
  }
  const setupLabour = [...aislesByDate.values()].reduce(
    (total, aisles) => {
      const dailySetupCost = aisles.size * assumptions.setupMinutes * assumptions.labourRate;
      return total + roundToCents(dailySetupCost);
    },
    0,
  );
  const grossMultiplier = (assumptions.phantomShare / BASE_ASSUMPTIONS.phantomShare)
    * (assumptions.recovery / BASE_ASSUMPTIONS.recovery)
    * (assumptions.impactDays / BASE_ASSUMPTIONS.impactDays);
  const adjustedGross = plan.reduce((total, item) => {
    const adjustedItemGross = getNumeric(item, "expected_gross_benefit") * grossMultiplier;
    return total + roundToCents(adjustedItemGross);
  }, 0);
  return {
    gross: adjustedGross,
    itemLabour,
    setupLabour,
    net: adjustedGross - itemLabour - setupLabour,
  };
}

function renderPlan(plan) {
  const headers = [
    "date", "sku_id", "aisle_id", "category", "abc_class", "gap_probability",
    "expected_gross_benefit", "net_item_value", "count_minutes",
    "days_since_last_count", "compliance_required",
  ];
  const rows = plan.map((item) => headers.map((header) => item[header]));
  renderTable(document.querySelector("#plan-table"), { headers, rows }, (value, header) => {
    if (header === "gap_probability") return `${(Number(value) * 100).toFixed(1)}%`;
    if (header === "expected_gross_benefit" || header === "net_item_value") {
      return formatCurrency(Number(value));
    }
    if (header === "count_minutes") return `${Number(value).toFixed(2)} min`;
    return value;
  });
}

function renderDailyChart(plan) {
  const days = new Map();
  for (const item of plan) {
    if (!days.has(item.date)) days.set(item.date, { count: 0, minutes: 0, aisles: new Set() });
    const day = days.get(item.date);
    day.count += 1;
    day.minutes += getNumeric(item, "count_minutes");
    day.aisles.add(item.aisle_id);
  }

  const chart = document.querySelector("#daily-chart");
  chart.replaceChildren();
  [...days.entries()].sort(([first], [second]) => first.localeCompare(second)).forEach(([date, day]) => {
    const totalMinutes = day.minutes + day.aisles.size * BASE_ASSUMPTIONS.setupMinutes;
    const row = document.createElement("div");
    row.className = "day-row";
    const label = document.createElement("span");
    label.className = "day-date";
    label.textContent = `${date} · ${day.count} counts`;
    const track = document.createElement("div");
    track.className = "bar-track";
    track.setAttribute("role", "img");
    track.setAttribute("aria-label", `${totalMinutes.toFixed(1)} of ${BASE_ASSUMPTIONS.dailyCapacity} minutes`);
    const fill = document.createElement("div");
    fill.className = "bar-fill";
    fill.style.width = `${Math.min(100, totalMinutes / BASE_ASSUMPTIONS.dailyCapacity * 100)}%`;
    track.append(fill);
    const total = document.createElement("span");
    total.className = "day-total";
    total.textContent = `${totalMinutes.toFixed(1)} / 240 min`;
    row.append(label, track, total);
    chart.append(row);
  });
}

function setScenario(plan) {
  const fields = {
    phantomShare: document.querySelector("#phantom-share"),
    recovery: document.querySelector("#recovery"),
    impactDays: document.querySelector("#impact-days"),
    labourRate: document.querySelector("#labour-rate"),
  };
  const outputs = {
    phantomShare: document.querySelector("#phantom-output"),
    recovery: document.querySelector("#recovery-output"),
    impactDays: document.querySelector("#impact-output"),
    labourRate: document.querySelector("#labour-output"),
  };

  const update = () => {
    const assumptions = Object.fromEntries(
      Object.entries(fields).map(([name, element]) => [name, Number(element.value)]),
    );
    outputs.phantomShare.textContent = `${Math.round(assumptions.phantomShare * 100)}%`;
    outputs.recovery.textContent = `${Math.round(assumptions.recovery * 100)}%`;
    outputs.impactDays.textContent = `${assumptions.impactDays.toFixed(1)} days`;
    outputs.labourRate.textContent = `${formatCurrency(assumptions.labourRate)}/min`;
    const metrics = makePlanMetrics(plan, { ...BASE_ASSUMPTIONS, ...assumptions });
    document.querySelector("#scenario-value").textContent = formatCurrency(metrics.net);
    document.querySelector("#scenario-breakdown").textContent =
      `Revalued gross benefit ${formatCurrency(metrics.gross)} − item labour ${formatCurrency(metrics.itemLabour)} − aisle setup labour ${formatCurrency(metrics.setupLabour)}.`;
  };
  Object.values(fields).forEach((element) => element.addEventListener("input", update));
  document.querySelector("#scenario-controls").addEventListener("reset", () => {
    window.setTimeout(update, 0);
  });
  update();
}

async function loadArtifact(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error(`Could not load ${path} (HTTP ${response.status}).`);
  return response.text();
}

async function main() {
  const status = document.querySelector("#load-status");
  try {
    const [day3, day4, csv] = await Promise.all([
      loadArtifact("../reports/day3_gap_model.md"),
      loadArtifact("../reports/day4_optimizer.md"),
      loadArtifact("../reports/day4_count_plan.csv"),
    ]);
    const oracle = markdownTable(day3, "## Held-out simulator-oracle comparison");
    const counted = markdownTable(day3, "## Held-out count-observed labels");
    const optimizer = markdownTable(day4, "## Feasible-plan comparison");
    const plan = parseCsv(csv);
    const modelRow = oracle.rows.find((row) => row[0] === "Logistic regression");
    const solverRow = optimizer.rows.find((row) => row[0] === "MILP / HiGHS");
    if (!modelRow || !solverRow || plan.length === 0) {
      throw new Error("Required model, solver, or plan rows are missing from the experiment artifacts.");
    }

    renderTable(document.querySelector("#oracle-table"), oracle);
    renderTable(document.querySelector("#counted-table"), counted);
    renderTable(document.querySelector("#optimizer-table"), optimizer);
    renderPlan(plan);
    renderDailyChart(plan);

    const precision = Number(modelRow[4]);
    const selectedCount = plan.length;
    const requiredCount = plan.filter((item) => item.compliance_required === "1").length;
    const baseValue = Number(solverRow[4]);
    if (!Number.isFinite(baseValue)) {
      throw new Error("The MILP base-plan value in the report is not numeric.");
    }
    document.querySelector("#kpi-counts").textContent = String(selectedCount);
    document.querySelector("#kpi-compliance").textContent = String(requiredCount);
    document.querySelector("#kpi-value").textContent = formatCurrency(baseValue);
    document.querySelector("#kpi-precision").textContent = `${(precision * 100).toFixed(1)}%`;
    setScenario(plan);
    status.textContent = "Loaded Day 3 model report, Day 4 solver report, and selected-plan CSV.";
  } catch (error) {
    status.textContent = `${error.message} Start the local server from the repository root and check that Day 3/Day 4 reports exist.`;
    status.classList.add("error");
  }
}

main();
