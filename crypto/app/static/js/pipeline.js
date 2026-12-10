/**
 * WaterMark Lab — Pipeline Visualization & Interactivity
 * Обеспечивает плавную интерактивность 5 шагов криптографического конвейера.
 */

export function initPipeline() {
  const steps = document.querySelectorAll(".flow-step");
  const labSection = document.getElementById("lab");

  steps.forEach((step) => {
    step.addEventListener("click", () => {
      const targetStep = step.getAttribute("data-step");

      // Скроллим к лаборатории
      if (labSection) {
        labSection.scrollIntoView({ behavior: "smooth", block: "start" });
      }

      // Переключаем соответствующую вкладку лаборатории
      if (targetStep === "msg" || targetStep === "aes" || targetStep === "rsa" || targetStep === "embed") {
        const hideTabBtn = document.querySelector('[data-tab="hide"]');
        if (hideTabBtn) hideTabBtn.click();

        // Подсвечиваем элемент
        let highlightEl = null;
        if (targetStep === "msg") highlightEl = document.getElementById("embed-message");
        if (targetStep === "aes") highlightEl = document.getElementById("embed-method-toggle");
        if (targetStep === "rsa") highlightEl = document.getElementById("lsb-rsa-info-box");
        if (targetStep === "embed") highlightEl = document.getElementById("btn-run-embed");

        if (highlightEl) {
          highlightEl.style.boxShadow = "0 0 20px var(--magenta)";
          setTimeout(() => {
            highlightEl.style.boxShadow = "";
          }, 1500);
        }
      } else if (targetStep === "extract") {
        const extractTabBtn = document.querySelector('[data-tab="extract"]');
        if (extractTabBtn) extractTabBtn.click();
      }

      // Визуальный активный класс для шага
      steps.forEach((s) => s.classList.remove("active"));
      step.classList.add("active");
    });
  });
}
