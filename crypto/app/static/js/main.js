/**
 * WaterMark Lab — Main Application Entry Point
 */

import { initHeroAnimation } from "./hero_anim.js";
import { initPipeline } from "./pipeline.js";
import { initLab } from "./lab.js";
import { initImageEncryption } from "./encryption.js";
import { initComparison } from "./compare.js";
import { initExperiments } from "./experiments.js";

document.addEventListener("DOMContentLoaded", () => {
  // 1. Управление темой (Светлая / Темная)
  initThemeToggle();

  // 2. Интерактивные всплывающие подсказки (Tooltips) для мобильных и десктопа
  initTooltips();

  // 3. Инициализация всех секций
  initHeroAnimation();
  initPipeline();
  const labController = initLab();
  initExperiments(() => (labController ? labController.getState() : {}));
  initImageEncryption();
  initComparison();
});

function initThemeToggle() {
  const toggleBtn = document.getElementById("theme-toggle-btn");
  const themeIcon = document.getElementById("theme-toggle-icon");
  const themeText = document.getElementById("theme-toggle-text");

  // Проверяем сохраненную тему или системные настройки
  const savedTheme = localStorage.getItem("wmlab_theme");
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const initialTheme = savedTheme || (prefersDark ? "dark" : "light");

  setTheme(initialTheme);

  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      setTheme(next);
      localStorage.setItem("wmlab_theme", next);
    });
  }

  function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    if (themeIcon && themeText) {
      if (theme === "dark") {
        themeIcon.textContent = "☀️";
        themeText.textContent = "Светлая";
      } else {
        themeIcon.textContent = "🌙";
        themeText.textContent = "Темная";
      }
    }
  }
}

function initTooltips() {
  const tooltips = document.querySelectorAll(".has-tooltip");

  tooltips.forEach((el) => {
    // Для тач-устройств (tap)
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      const isActive = el.classList.contains("active-tap");
      tooltips.forEach((t) => t.classList.remove("active-tap"));
      if (!isActive) el.classList.add("active-tap");
    });
  });

  document.addEventListener("click", () => {
    tooltips.forEach((t) => t.classList.remove("active-tap"));
  });
}
