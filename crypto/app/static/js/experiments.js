/**
 * WaterMark Lab — Phase 1 Experiments
 * a) Серия из 11 атак (POST /api/attack-suite): анимированная таблица, групповая гистограмма, экспорт CSV.
 * b) Сила vs качество (POST /api/strength-sweep): два связанных линейных графика (PSNR и BER) и вывод.
 */

import { api } from "./api.js";

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function initExperiments(getLabContext) {
  initAttackSuite(getLabContext);
  initStrengthSweep(getLabContext);
}

// ---------------------------------------------------------------------------
// Phase 1a: Набор из 11 атак + таблица + график + CSV
// ---------------------------------------------------------------------------
function initAttackSuite(getLabContext) {
  const btnRun = document.getElementById("btn-run-attack-suite");
  const loadingEl = document.getElementById("attack-suite-loading");
  const errorEl = document.getElementById("attack-suite-error");
  const cardEl = document.getElementById("attack-suite-card");
  const tbodyEl = document.getElementById("attack-suite-tbody");
  const chartWrap = document.getElementById("attack-suite-chart-wrap");
  const btnCsv = document.getElementById("btn-download-attack-csv");

  if (!btnRun) return;

  let lastSuiteResults = null;

  btnRun.addEventListener("click", async () => {
    const ctx = getLabContext ? getLabContext() : {};
    const imageData = ctx.coverImage || ctx.attackTargetImage || "sample:cover";
    const message = (ctx.message || "").trim() || "WaterMark Lab: тест устойчивости";
    const passphrase = (ctx.passphrase || "").trim() || "wmlab-test";
    const strength = ctx.strength || 35.0;

    errorEl.style.display = "none";
    errorEl.textContent = "";
    loadingEl.style.display = "flex";
    btnRun.disabled = true;

    try {
      const res = await api.attackSuite({
        imageData,
        message,
        passphrase,
        strength,
      });

      lastSuiteResults = res;
      cardEl.style.display = "flex";
      renderAttackSuiteTable(tbodyEl, res.results);
      renderGroupedBarChart(chartWrap, res.results);
    } catch (err) {
      errorEl.textContent = `Ошибка серии атак: ${err.message || String(err)}`;
      errorEl.style.display = "block";
    } finally {
      loadingEl.style.display = "none";
      btnRun.disabled = false;
    }
  });

  if (btnCsv) {
    btnCsv.addEventListener("click", () => {
      if (!lastSuiteResults || !lastSuiteResults.results) return;
      const rows = [
        ["Атака", "LSB BER (%)", "Статус LSB", "DCT BER (%)", "Статус DCT"],
        ...lastSuiteResults.results.map((r) => [
          r.label,
          (r.lsb_ber * 100).toFixed(2),
          r.lsb_alive ? "Жив" : "Разрушен",
          (r.dct_ber * 100).toFixed(2),
          r.dct_alive ? "Жив" : "Разрушен",
        ]),
      ];
      const csvText =
        "\uFEFF" +
        rows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\n");
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "watermark_attack_suite.csv";
      link.click();
    });
  }
}

function renderAttackSuiteTable(tbodyEl, results) {
  if (!tbodyEl) return;
  tbodyEl.innerHTML = results
    .map((r, idx) => {
      const lsbPct = `${(r.lsb_ber * 100).toFixed(1)}%`;
      const dctPct = `${(r.dct_ber * 100).toFixed(1)}%`;
      const lsbChip = r.lsb_alive
        ? '<span class="badge-chip-sm badge-alive">✓ Жив</span>'
        : '<span class="badge-chip-sm badge-destroyed">✗ Разрушен</span>';
      const dctChip = r.dct_alive
        ? '<span class="badge-chip-sm badge-alive">✓ Жив</span>'
        : '<span class="badge-chip-sm badge-destroyed">✗ Разрушен</span>';
      const delay = (idx * 0.04).toFixed(2);
      return `
        <tr style="animation-delay: ${delay}s;">
          <td><strong>${escapeHtml(r.label)}</strong></td>
          <td style="font-family: var(--font-mono);">${lsbPct}</td>
          <td>${lsbChip}</td>
          <td style="font-family: var(--font-mono);">${dctPct}</td>
          <td>${dctChip}</td>
        </tr>
      `;
    })
    .join("");
}

function renderGroupedBarChart(container, results) {
  if (!container || !results || !results.length) return;

  const width = 760;
  const height = 240;
  const padL = 42;
  const padR = 16;
  const padT = 18;
  const padB = 56;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxBerPct = 60; // BER обычно 0..55%

  const n = results.length;
  const groupW = plotW / n;
  const barW = Math.min(18, Math.max(8, (groupW - 10) / 2));

  // Сетка Y (0%, 20%, 40%, 60%)
  let gridSvg = "";
  [0, 20, 40, 60].forEach((val) => {
    const y = padT + plotH - (val / maxBerPct) * plotH;
    gridSvg += `
      <line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="currentColor" stroke-opacity="0.12" stroke-dasharray="3,3" />
      <text x="${padL - 6}" y="${y + 4}" text-anchor="end" font-size="10" fill="var(--text-muted)" font-family="var(--font-mono)">${val}%</text>
    `;
  });

  let barsSvg = "";
  results.forEach((r, i) => {
    const cx = padL + i * groupW + groupW / 2;
    const lsbPct = Math.min(maxBerPct, r.lsb_ber * 100);
    const dctPct = Math.min(maxBerPct, r.dct_ber * 100);

    const hLsb = Math.max(2, (lsbPct / maxBerPct) * plotH);
    const hDct = Math.max(2, (dctPct / maxBerPct) * plotH);

    const yLsb = padT + plotH - hLsb;
    const yDct = padT + plotH - hDct;

    const xLsb = cx - barW - 1.5;
    const xDct = cx + 1.5;

    // Короткая подпись оси X
    const shortLabel = r.label
      .replace("Размытие ", "Blur ")
      .replace("Масштаб ", "Scale ")
      .replace("Обрезка ", "Crop ")
      .replace("Поворот ", "Rot ");

    barsSvg += `
      <g>
        <title>${escapeHtml(r.label)} — LSB: ${(r.lsb_ber * 100).toFixed(1)}%, DCT: ${(r.dct_ber * 100).toFixed(1)}%</title>
        <rect x="${xLsb}" y="${yLsb}" width="${barW}" height="${hLsb}" rx="3" fill="var(--orange)" />
        <rect x="${xDct}" y="${yDct}" width="${barW}" height="${hDct}" rx="3" fill="var(--indigo)" />
        <text x="${cx}" y="${padT + plotH + 14}" text-anchor="end" font-size="9.5" fill="var(--text-muted)"
          transform="rotate(-28, ${cx}, ${padT + plotH + 14})">${escapeHtml(shortLabel)}</text>
      </g>
    `;
  });

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Групповая диаграмма BER для LSB и DCT">
      ${gridSvg}
      <line x1="${padL}" y1="${padT + plotH}" x2="${width - padR}" y2="${padT + plotH}" stroke="var(--border-color)" />
      ${barsSvg}
    </svg>
  `;
}

// ---------------------------------------------------------------------------
// Phase 1b: Сила встраивания vs качество (два связанных линейных графика)
// ---------------------------------------------------------------------------
function initStrengthSweep(getLabContext) {
  const btnSweep = document.getElementById("btn-run-sweep");
  const loadingEl = document.getElementById("sweep-loading");
  const errorEl = document.getElementById("sweep-error");
  const psnrWrap = document.getElementById("sweep-chart-psnr");
  const berWrap = document.getElementById("sweep-chart-ber");
  const readoutEl = document.getElementById("sweep-hover-readout");
  const conclusionEl = document.getElementById("sweep-conclusion");
  const sectionEl = document.getElementById("strength-sweep");

  if (!btnSweep || !psnrWrap || !berWrap) return;

  let currentPoints = [];
  let hasAutoRun = false;

  async function runSweep() {
    const ctx = getLabContext ? getLabContext() : {};
    const imageData = ctx.coverImage || "sample:cover";
    const message = (ctx.message || "").trim() || "WaterMark Lab: тест устойчивости";
    const passphrase = (ctx.passphrase || "").trim() || "wmlab-test";

    errorEl.style.display = "none";
    errorEl.textContent = "";
    loadingEl.style.display = "flex";
    btnSweep.disabled = true;

    try {
      const res = await api.strengthSweep({ imageData, message, passphrase });
      currentPoints = res.points || [];
      renderLinkedSweepCharts(psnrWrap, berWrap, readoutEl, currentPoints, res.jpeg_quality);

      if (conclusionEl) {
        conclusionEl.textContent = res.conclusion;
        conclusionEl.style.display = "block";
      }
    } catch (err) {
      errorEl.textContent = `Ошибка эксперимента: ${err.message || String(err)}`;
      errorEl.style.display = "block";
    } finally {
      loadingEl.style.display = "none";
      btnSweep.disabled = false;
    }
  }

  btnSweep.addEventListener("click", runSweep);

  // Автозапуск при первом появлении секции в окне просмотра
  if (sectionEl && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting) && !hasAutoRun) {
          hasAutoRun = true;
          runSweep();
          observer.disconnect();
        }
      },
      { threshold: 0.15 }
    );
    observer.observe(sectionEl);
  }
}

function renderLinkedSweepCharts(psnrWrap, berWrap, readoutEl, points, jpegQuality = 75) {
  if (!points || !points.length) return;

  const psnrMin = Math.floor(Math.min(...points.map((p) => p.psnr)) - 2);
  const psnrMax = Math.ceil(Math.max(...points.map((p) => p.psnr)) + 2);
  const berValues = points.map((p) => p.ber * 100);
  const berMax = Math.max(5, Math.ceil(Math.max(...berValues) * 1.25));

  psnrWrap.innerHTML = buildLineChartSvg(points, {
    yKey: "psnr",
    yScale: (p) => p.psnr,
    yMin: psnrMin,
    yMax: psnrMax,
    ySuffix: " дБ",
    color: "var(--orange)",
    chartId: "psnr",
  });

  berWrap.innerHTML = buildLineChartSvg(points, {
    yKey: "ber",
    yScale: (p) => p.ber * 100,
    yMin: 0,
    yMax: berMax,
    ySuffix: "%",
    color: "var(--indigo)",
    chartId: "ber",
  });

  // Синхронизация наведения между двумя графиками
  const allTargets = [
    ...psnrWrap.querySelectorAll("[data-sweep-idx]"),
    ...berWrap.querySelectorAll("[data-sweep-idx]"),
  ];

  function setActiveIndex(idx) {
    [psnrWrap, berWrap].forEach((wrap) => {
      wrap.querySelectorAll(".sweep-crosshair").forEach((el) => {
        el.style.opacity = el.getAttribute("data-idx") === String(idx) ? "1" : "0";
      });
      wrap.querySelectorAll(".sweep-dot-active").forEach((el) => {
        el.style.opacity = el.getAttribute("data-idx") === String(idx) ? "1" : "0";
      });
    });

    const p = points[idx];
    if (p && readoutEl) {
      const status = p.alive ? "✓ жив" : "✗ разрушен";
      readoutEl.textContent = `Δ=${Math.round(p.strength)} | PSNR: ${p.psnr.toFixed(1)} дБ | BER (Q=${jpegQuality}): ${(p.ber * 100).toFixed(2)}% | ${status}`;
    }
  }

  allTargets.forEach((el) => {
    const idx = Number(el.getAttribute("data-sweep-idx"));
    el.addEventListener("mouseenter", () => setActiveIndex(idx));
    el.addEventListener("focus", () => setActiveIndex(idx));
    el.addEventListener("click", () => setActiveIndex(idx));
  });

  // По умолчанию подсвечиваем центральную точку (Δ=35 или индекс 2)
  setActiveIndex(Math.min(2, points.length - 1));
}

function buildLineChartSvg(points, cfg) {
  const width = 420;
  const height = 210;
  const padL = 48;
  const padR = 20;
  const padT = 18;
  const padB = 36;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const span = Math.max(1e-6, cfg.yMax - cfg.yMin);

  const coords = points.map((p, i) => {
    const x = padL + (points.length === 1 ? plotW / 2 : (i / (points.length - 1)) * plotW);
    const val = cfg.yScale(p);
    const y = padT + plotH - ((val - cfg.yMin) / span) * plotH;
    return { x, y, val, p, i };
  });

  // Горизонтальная сетка (3 уровня)
  let gridSvg = "";
  [0, 0.5, 1].forEach((t) => {
    const val = cfg.yMin + span * t;
    const y = padT + plotH - t * plotH;
    gridSvg += `
      <line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="currentColor" stroke-opacity="0.12" stroke-dasharray="3,3" />
      <text x="${padL - 6}" y="${y + 4}" text-anchor="end" font-size="10" fill="var(--text-muted)" font-family="var(--font-mono)">${val.toFixed(cfg.yKey === "ber" ? 1 : 0)}${cfg.ySuffix}</text>
    `;
  });

  const pathD = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
    .join(" ");

  const areaD =
    pathD +
    ` L ${coords[coords.length - 1].x.toFixed(1)} ${padT + plotH} L ${coords[0].x.toFixed(1)} ${padT + plotH} Z`;

  let nodesSvg = "";
  const hitW = plotW / Math.max(1, points.length);

  coords.forEach((c) => {
    nodesSvg += `
      <line class="sweep-crosshair" data-idx="${c.i}" x1="${c.x}" y1="${padT}" x2="${c.x}" y2="${padT + plotH}"
        stroke="${cfg.color}" stroke-width="1.5" stroke-dasharray="3,3" style="opacity: 0; transition: opacity 0.15s;" />
      <circle class="sweep-dot-active" data-idx="${c.i}" cx="${c.x}" cy="${c.y}" r="8"
        fill="${cfg.color}" fill-opacity="0.22" style="opacity: 0; transition: opacity 0.15s;" />
      <circle cx="${c.x}" cy="${c.y}" r="4.5" fill="${cfg.color}" stroke="var(--surface)" stroke-width="1.5" />
      <text x="${c.x}" y="${padT + plotH + 18}" text-anchor="middle" font-size="10.5" fill="var(--text-muted)" font-family="var(--font-mono)">Δ=${Math.round(c.p.strength)}</text>
      <rect data-sweep-idx="${c.i}" tabindex="0" x="${c.x - hitW / 2}" y="${padT}" width="${hitW}" height="${plotH + padB}"
        fill="transparent" style="cursor: pointer; outline: none;" />
    `;
  });

  return `
    <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="График ${cfg.chartId}">
      ${gridSvg}
      <path d="${areaD}" fill="${cfg.color}" fill-opacity="0.1" />
      <path d="${pathD}" fill="none" stroke="${cfg.color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
      ${nodesSvg}
    </svg>
  `;
}
