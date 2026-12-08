/* Chart.js initialisation + mobile navigation drawer + HTMX helpers */

(function () {
  "use strict";

  const chartInstances = new Map();

  function readToken(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function formatIndianAxis(value) {
    const abs = Math.abs(value);
    const sign = value < 0 ? "-" : "";
    if (abs >= 10000000) {
      return sign + "INR " + (abs / 10000000).toFixed(1) + " Cr";
    }
    if (abs >= 100000) {
      return sign + "INR " + (abs / 100000).toFixed(1) + " L";
    }
    return sign + "INR " + Math.round(abs).toLocaleString("en-IN");
  }

  function formatUnitsAxis(value) {
    const abs = Math.abs(value);
    const sign = value < 0 ? "-" : "";
    if (abs >= 100000) {
      return sign + (abs / 100000).toFixed(1) + " L";
    }
    return sign + Math.round(abs).toLocaleString("en-IN");
  }

  function buildCharts() {
    if (typeof Chart === "undefined") {
      return;
    }

    const accent = readToken("--accent") || "#0B6B66";
    const textMuted = readToken("--text-muted") || "#53575C";
    const text = readToken("--text") || "#1B1D1F";
    const divider = readToken("--divider") || "#E2E2DE";
    const warning = readToken("--warning") || "#855000";
    const danger = readToken("--danger") || "#B3261E";

    Chart.defaults.color = textMuted;
    Chart.defaults.font.family = readToken("--font-sans") || "system-ui, sans-serif";

    document.querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
      const existing = chartInstances.get(canvas.id);
      if (existing) {
        existing.destroy();
        chartInstances.delete(canvas.id);
      }

      let spec;
      try {
        spec = JSON.parse(canvas.getAttribute("data-chart") || "{}");
      } catch (err) {
        return;
      }

      const isCurrency = spec.unit === "INR";
      const seriesPalette = [accent, textMuted, warning, danger];

      const datasets = (spec.datasets || []).map(function (ds, idx) {
        const color = ds.role === "target" ? textMuted : seriesPalette[idx % seriesPalette.length];
        const base = {
          label: ds.label,
          data: ds.data,
          borderColor: color,
          backgroundColor: ds.type === "line" ? "transparent" : color,
          borderWidth: ds.role === "target" ? 2 : 2,
          tension: 0.2,
          pointRadius: ds.type === "line" ? 2 : 0,
        };
        if (ds.role === "target") {
          base.borderDash = [6, 4];
        }
        return base;
      });

      const chart = new Chart(canvas.getContext("2d"), {
        type: spec.type || "line",
        data: {
          labels: spec.labels || [],
          datasets: datasets,
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches
            ? false
            : { duration: 150 },
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: {
              display: (spec.datasets || []).length > 1,
              position: "top",
              align: "start",
              labels: { boxWidth: 12, color: text },
            },
            tooltip: {
              callbacks: {
                label: function (ctx) {
                  const val = ctx.parsed.y;
                  if (isCurrency) {
                    return ctx.dataset.label + ": INR " + Math.round(val).toLocaleString("en-IN");
                  }
                  return ctx.dataset.label + ": " + Math.round(val).toLocaleString("en-IN") + " units";
                },
              },
            },
          },
          scales: {
            x: {
              grid: { display: false },
              ticks: { color: textMuted, maxRotation: 0, autoSkip: true },
            },
            y: {
              beginAtZero: true,
              grid: { color: divider },
              title: {
                display: true,
                text: spec.unit || "INR",
                color: textMuted,
              },
              ticks: {
                color: textMuted,
                callback: function (value) {
                  return isCurrency ? formatIndianAxis(value) : formatUnitsAxis(value);
                },
              },
            },
          },
        },
      });

      chartInstances.set(canvas.id, chart);
    });
  }

  function setupMobileNav() {
    const toggleBtn = document.getElementById("mobile-menu-toggle");
    const rail = document.getElementById("side-rail");
    const backdrop = document.getElementById("rail-backdrop");
    if (!toggleBtn || !rail || !backdrop) {
      return;
    }

    function setOpen(open) {
      rail.classList.toggle("is-open", open);
      backdrop.classList.toggle("is-open", open);
      toggleBtn.setAttribute("aria-expanded", open ? "true" : "false");
    }

    toggleBtn.addEventListener("click", function () {
      const currentlyOpen = rail.classList.contains("is-open");
      setOpen(!currentlyOpen);
    });

    backdrop.addEventListener("click", function () {
      setOpen(false);
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && rail.classList.contains("is-open")) {
        setOpen(false);
        toggleBtn.focus();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    setupMobileNav();
    buildCharts();
  });

  document.body.addEventListener("htmx:afterSwap", function () {
    buildCharts();
  });

  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function () {
      buildCharts();
    });
  }
})();
