/**
 * WaterMark Lab — LSB vs DCT Comparative Analysis Card
 * Анимированные шкалы сравнения (невидимость, вместимость, робастность).
 */

export function initComparison() {
  const compSection = document.getElementById("compare");
  if (!compSection) return;

  const barLsbInvis = document.getElementById("bar-lsb-invis");
  const barDctInvis = document.getElementById("bar-dct-invis");
  const barLsbCap = document.getElementById("bar-lsb-cap");
  const barDctCap = document.getElementById("bar-dct-cap");
  const barLsbRob = document.getElementById("bar-lsb-rob");
  const barDctRob = document.getElementById("bar-dct-rob");

  let animated = false;

  function triggerBarsAnimation() {
    if (animated) return;
    animated = true;

    // Невидимость (PSNR)
    if (barLsbInvis) barLsbInvis.style.width = "96%";
    if (barDctInvis) barDctInvis.style.width = "78%";

    // Вместимость
    if (barLsbCap) barLsbCap.style.width = "95%";
    if (barDctCap) barDctCap.style.width = "18%";

    // Устойчивость (Робастность к JPEG/шумам)
    if (barLsbRob) barLsbRob.style.width = "5%";
    if (barDctRob) barDctRob.style.width = "92%";
  }

  // Запуск при появлении в области видимости
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          triggerBarsAnimation();
        }
      });
    },
    { threshold: 0.25 }
  );

  observer.observe(compSection);
}
