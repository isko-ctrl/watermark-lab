/**
 * WaterMark Lab — Image Encryption Module (ECB, CBC, CTR)
 * Визуализация уязвимости ECB и сравнение с CBC/CTR (энтропия, корреляция, гистограммы).
 */

import { api } from "./api.js";

export function initImageEncryption() {
  const encModeBtns = document.querySelectorAll(".cipher-mode-btn");
  const origImgEl = document.getElementById("cipher-orig-img");
  const encImgEl = document.getElementById("cipher-enc-img");

  const origEntropyEl = document.getElementById("cipher-entropy-orig");
  const encEntropyEl = document.getElementById("cipher-entropy-enc");
  const origCorrEl = document.getElementById("cipher-corr-orig");
  const encCorrEl = document.getElementById("cipher-corr-enc");

  const origCanvas = document.getElementById("hist-canvas-orig");
  const encCanvas = document.getElementById("hist-canvas-enc");
  const insightText = document.getElementById("cipher-insight-text");

  let currentMode = "ecb";
  let currentImage = "sample:flat_pattern";

  // Отрисовка гистограммы на Canvas
  function drawHistogram(canvas, bins, colorGradient) {
    if (!canvas || !bins || bins.length === 0) return;
    const ctx = canvas.getContext("2d");
    const width = canvas.width = canvas.clientWidth * window.devicePixelRatio || 300;
    const height = canvas.height = canvas.clientHeight * window.devicePixelRatio || 90;

    ctx.clearRect(0, 0, width, height);

    const maxCount = Math.max(...bins, 1);
    const barWidth = width / bins.length;

    // Градиент заливки
    const grad = ctx.createLinearGradient(0, height, 0, 0);
    grad.addColorStop(0, colorGradient[0]);
    grad.addColorStop(1, colorGradient[1]);

    ctx.fillStyle = grad;

    bins.forEach((count, i) => {
      const barHeight = (count / maxCount) * (height - 6);
      const x = i * barWidth;
      const y = height - barHeight;
      ctx.fillRect(x, y, barWidth - 1, barHeight);
    });
  }

  async function updateCipher() {
    try {
      const res = await api.encryptImage({
        imageData: currentImage,
        mode: currentMode,
      });

      origImgEl.src = res.original_image;
      encImgEl.src = res.encrypted_image;

      origEntropyEl.textContent = `${res.original_entropy.toFixed(3)} бит`;
      encEntropyEl.textContent = `${res.encrypted_entropy.toFixed(3)} бит`;

      origCorrEl.textContent = res.original_correlation.toFixed(4);
      encCorrEl.textContent = res.encrypted_correlation.toFixed(4);

      drawHistogram(origCanvas, res.original_histogram, ["#c94b9b", "#ff9a5a"]);
      drawHistogram(encCanvas, res.encrypted_histogram, ["#3b3fd8", "#c94b9b"]);

      if (currentMode === "ecb") {
        insightText.innerHTML = `
          <strong>Утечка паттернов ECB (Electronic Codebook):</strong><br>
          Каждый 16-байтный блок пикселей шифруется независимо. Однотонные области дают абсолютно идентичные блоки шифртекста, сохраняя видимые контуры и силуэт объекта.
        `;
      } else if (currentMode === "cbc") {
        insightText.innerHTML = `
          <strong>Сцепление блоков CBC (Cipher Block Chaining):</strong><br>
          Каждый блок XOR-ится с шифртекстом предыдущего. Одинаковые пиксели превращаются в разный псевдослучайный шум. Корреляция стремится к 0.
        `;
      } else {
        insightText.innerHTML = `
          <strong>Режим счетчика CTR (Counter Mode):</strong><br>
          AES генерирует псевдослучайную гамму на основе счетчика (nonce + counter). Шифрование превращается в потоковое, энтропия идеальна (~7.99 бит/пиксель).
        `;
      }
    } catch (err) {
      console.error("Ошибка блочного шифрования:", err);
    }
  }

  encModeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      encModeBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentMode = btn.getAttribute("data-mode");
      updateCipher();
    });
  });

  // Автозагрузка сэмпла при инициализации
  updateCipher();
}
