/**
 * WaterMark Lab — Lab Tab Controller (Hide, Extract, Attack)
 */

import { api } from "./api.js";

export function initLab() {
  // Состояние лаборатории
  const state = {
    coverImage: null,
    lastEmbedResult: null,
    activeTab: "hide",
    embedMethod: "lsb",
    extractMethod: "lsb",
    attackType: "jpeg",
  };

  // Элементы DOM - Вкладки
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanes = document.querySelectorAll(".tab-pane");

  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const tabName = btn.getAttribute("data-tab");
      state.activeTab = tabName;

      tabBtns.forEach((b) => b.classList.remove("active"));
      tabPanes.forEach((p) => p.classList.remove("active"));

      btn.classList.add("active");
      const targetPane = document.getElementById(`tab-${tabName}`);
      if (targetPane) targetPane.classList.add("active");
    });
  });

  // -------------------------------------------------------------
  // TAB 1: Внедрение (Hide)
  // -------------------------------------------------------------
  const dropzoneCover = document.getElementById("dropzone-cover");
  const fileInputCover = document.getElementById("file-input-cover");
  const coverPreview = document.getElementById("cover-preview-img");
  const messageInput = document.getElementById("embed-message");
  const charCounter = document.getElementById("char-counter");
  const methodLsbBtn = document.getElementById("opt-method-lsb");
  const methodDctBtn = document.getElementById("opt-method-dct");
  const lsbInfoBox = document.getElementById("lsb-rsa-info-box");
  const dctControlsBox = document.getElementById("dct-controls-box");
  const dctStrengthSlider = document.getElementById("dct-strength-slider");
  const dctStrengthVal = document.getElementById("dct-strength-val");
  const dctPassphrase = document.getElementById("dct-passphrase");
  const capBarFill = document.getElementById("cap-bar-fill");
  const capTextVal = document.getElementById("cap-text-val");
  const btnRunEmbed = document.getElementById("btn-run-embed");
  const stagedModal = document.getElementById("staged-modal");
  const embedResultsBox = document.getElementById("embed-results-box");

  // Переключение LSB / DCT
  function setEmbedMethod(method) {
    state.embedMethod = method;
    if (method === "lsb") {
      methodLsbBtn.classList.add("active");
      methodDctBtn.classList.remove("active");
      lsbInfoBox.style.display = "block";
      dctControlsBox.style.display = "none";
    } else {
      methodDctBtn.classList.add("active");
      methodLsbBtn.classList.remove("active");
      lsbInfoBox.style.display = "none";
      dctControlsBox.style.display = "block";
    }
    updateCapacityMeter();
  }

  methodLsbBtn.addEventListener("click", () => setEmbedMethod("lsb"));
  methodDctBtn.addEventListener("click", () => setEmbedMethod("dct"));

  dctStrengthSlider.addEventListener("input", (e) => {
    dctStrengthVal.textContent = e.target.value;
  });

  // Счетчик символов и емкость
  async function updateCapacityMeter() {
    const textLen = messageInput.value.length;
    charCounter.textContent = `${textLen} / 500`;

    try {
      const cap = await api.getCapacity(512, 512, state.embedMethod, parseFloat(dctStrengthSlider.value));
      const maxChars = cap.max_chars || 100;
      const pct = Math.min(100, Math.round((textLen / maxChars) * 100));

      capBarFill.style.width = `${pct}%`;
      capTextVal.textContent = `${textLen} / ${maxChars} символов (${pct}%)`;

      if (pct > 90) {
        capBarFill.style.background = "var(--orange)";
      } else {
        capBarFill.style.background = "var(--sunset-gradient)";
      }
    } catch (_) {}
  }

  messageInput.addEventListener("input", updateCapacityMeter);

  // Drag & drop и выбор файла
  function handleFileSelect(file) {
    if (!file || !file.type.startsWith("image/")) {
      alert("Пожалуйста, выберите файл изображения (PNG, JPG, WEBP).");
      return;
    }
    const reader = new FileReader();
    reader.onload = (e) => {
      state.coverImage = e.target.result;
      coverPreview.src = state.coverImage;
      coverPreview.style.display = "block";
      dropzoneCover.querySelector(".dropzone-content").style.display = "none";
      updateCapacityMeter();
    };
    reader.readAsDataURL(file);
  }

  dropzoneCover.addEventListener("click", () => fileInputCover.click());
  fileInputCover.addEventListener("change", (e) => handleFileSelect(e.target.files[0]));

  dropzoneCover.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzoneCover.classList.add("dragover");
  });
  dropzoneCover.addEventListener("dragleave", () => dropzoneCover.classList.remove("dragover"));
  dropzoneCover.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzoneCover.classList.remove("dragover");
    handleFileSelect(e.dataTransfer.files[0]);
  });

  // Кнопка быстрого выбора встроенного сэмпла
  const samplePickCoverBtn = document.getElementById("btn-pick-sample-cover");
  if (samplePickCoverBtn) {
    samplePickCoverBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      state.coverImage = "sample:cover";
      coverPreview.src = "/api/sample-images"; // обновится при получении
      api.getSampleImages().then((res) => {
        const found = res.samples.find((s) => s.id === "cover");
        if (found) {
          state.coverImage = found.url;
          coverPreview.src = found.url;
          coverPreview.style.display = "block";
          dropzoneCover.querySelector(".dropzone-content").style.display = "none";
          updateCapacityMeter();
        }
      });
    });
  }

  // Поэтапная анимация внедрения
  async function runStagedProgress(method) {
    stagedModal.style.display = "block";
    const step1 = document.getElementById("stage-step-1");
    const step2 = document.getElementById("stage-step-2");
    const step3 = document.getElementById("stage-step-3");

    step1.className = "staged-step-item active";
    step2.className = "staged-step-item";
    step3.className = "staged-step-item";

    await new Promise((r) => setTimeout(r, 250));
    step1.className = "staged-step-item done";
    step2.className = "staged-step-item active";

    await new Promise((r) => setTimeout(r, 300));
    step2.className = "staged-step-item done";
    step3.className = "staged-step-item active";

    await new Promise((r) => setTimeout(r, 250));
    step3.className = "staged-step-item done";
  }

  // Анимация числовых счетчиков
  function animateCounter(element, targetVal, decimals = 2, duration = 800) {
    const startTime = performance.now();
    const startVal = 0;

    function update(now) {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / duration);
      // easeOutExpo
      const ease = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
      const current = startVal + (targetVal - startVal) * ease;
      element.textContent = current.toFixed(decimals);

      if (progress < 1) {
        requestAnimationFrame(update);
      } else {
        element.textContent = targetVal.toFixed(decimals);
      }
    }
    requestAnimationFrame(update);
  }

  // Запуск внедрения
  btnRunEmbed.addEventListener("click", async () => {
    if (!state.coverImage) {
      alert("Пожалуйста, загрузите изображение или выберите готовый сэмпл.");
      return;
    }
    const message = messageInput.value.trim();
    if (!message) {
      alert("Пожалуйста, введите текст скрываемого сообщения.");
      return;
    }
    if (state.embedMethod === "dct" && !dctPassphrase.value.trim()) {
      alert("Для метода DCT введите парольную фразу.");
      return;
    }

    btnRunEmbed.disabled = true;
    try {
      const progressPromise = runStagedProgress(state.embedMethod);

      const res = await api.embed({
        imageData: state.coverImage,
        message,
        method: state.embedMethod,
        strength: parseFloat(dctStrengthSlider.value),
        passphrase: dctPassphrase.value.trim(),
      });

      await progressPromise;
      stagedModal.style.display = "none";

      state.lastEmbedResult = res;
      renderEmbedResults(res);
    } catch (err) {
      stagedModal.style.display = "none";
      alert(`Ошибка внедрения: ${err.message}`);
    } finally {
      btnRunEmbed.disabled = false;
    }
  });

  // Отрисовка результатов внедрения
  function renderEmbedResults(res) {
    embedResultsBox.style.display = "block";

    // Слайдер сравнения До / После
    const sliderContainer = document.getElementById("compare-slider");
    const beforeImg = document.getElementById("slider-img-before");
    const afterImg = document.getElementById("slider-img-after");
    const divider = document.getElementById("slider-divider");
    const afterLayer = document.getElementById("slider-layer-after");

    beforeImg.src = state.coverImage;
    afterImg.src = res.watermarked_image;

    // Сброс слайдера на 50%
    afterLayer.style.width = "50%";
    divider.style.left = "50%";

    // Разностное изображение
    const diffImg = document.getElementById("diff-heatmap-img");
    diffImg.src = res.difference_image;

    // Счетчики метрик
    animateCounter(document.getElementById("metric-psnr-val"), res.metrics.psnr, 2);
    animateCounter(document.getElementById("metric-ssim-val"), res.metrics.ssim, 4);
    animateCounter(document.getElementById("metric-mse-val"), res.metrics.mse, 4);

    // Кнопки скачивания
    const btnDownloadWatermarked = document.getElementById("btn-download-watermarked");
    btnDownloadWatermarked.onclick = () => {
      const link = document.createElement("a");
      link.href = res.watermarked_image;
      link.download = `watermarked_${res.method}.png`;
      link.click();
    };

    const btnDownloadKey = document.getElementById("btn-download-key");
    if (res.private_key_pem) {
      btnDownloadKey.style.display = "inline-flex";
      btnDownloadKey.onclick = () => {
        const blob = new Blob([res.private_key_pem], { type: "application/x-pem-file" });
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = "watermark_private_rsa.pem";
        link.click();
      };
    } else {
      btnDownloadKey.style.display = "none";
    }

    // Кнопка перехода к извлечению
    const btnSendToExtract = document.getElementById("btn-quick-extract");
    if (btnSendToExtract) {
      btnSendToExtract.onclick = () => {
        document.querySelector('[data-tab="extract"]').click();
        prepareExtractWithEmbedResult(res);
      };
    }

    // Кнопка перехода к атаке
    const btnSendToAttack = document.getElementById("btn-quick-attack");
    if (btnSendToAttack) {
      btnSendToAttack.onclick = () => {
        document.querySelector('[data-tab="attack"]').click();
        prepareAttackWithEmbedResult(res);
      };
    }
  }

  // Интерактивный Before / After слайдер с мышью и тачем
  initBeforeAfterSlider();

  // -------------------------------------------------------------
  // TAB 2: Извлечение (Extract)
  // -------------------------------------------------------------
  const dropzoneExtract = document.getElementById("dropzone-extract");
  const fileInputExtract = document.getElementById("file-input-extract");
  const extractPreview = document.getElementById("extract-preview-img");
  const extractMethodLsbBtn = document.getElementById("opt-extract-lsb");
  const extractMethodDctBtn = document.getElementById("opt-extract-dct");
  const extractRsaBox = document.getElementById("extract-rsa-box");
  const extractDctBox = document.getElementById("extract-dct-box");
  const extractRsaInput = document.getElementById("extract-rsa-pem");
  const extractDctPassphrase = document.getElementById("extract-dct-passphrase");
  const btnRunExtract = document.getElementById("btn-run-extract");
  const extractResultCard = document.getElementById("extract-result-card");
  const extractResultText = document.getElementById("extract-result-text");
  const extractErrorAlert = document.getElementById("extract-error-alert");

  let extractImage = null;

  function setExtractMethod(method) {
    state.extractMethod = method;
    if (method === "lsb") {
      extractMethodLsbBtn.classList.add("active");
      extractMethodDctBtn.classList.remove("active");
      extractRsaBox.style.display = "block";
      extractDctBox.style.display = "none";
    } else {
      extractMethodDctBtn.classList.add("active");
      extractMethodLsbBtn.classList.remove("active");
      extractRsaBox.style.display = "none";
      extractDctBox.style.display = "block";
    }
  }

  extractMethodLsbBtn.addEventListener("click", () => setExtractMethod("lsb"));
  extractMethodDctBtn.addEventListener("click", () => setExtractMethod("dct"));

  dropzoneExtract.addEventListener("click", () => fileInputExtract.click());
  fileInputExtract.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onload = (evt) => {
        extractImage = evt.target.result;
        extractPreview.src = extractImage;
        extractPreview.style.display = "block";
        dropzoneExtract.querySelector(".dropzone-content").style.display = "none";
      };
      reader.readAsDataURL(file);
    }
  });

  function prepareExtractWithEmbedResult(res) {
    extractImage = res.watermarked_image;
    extractPreview.src = extractImage;
    extractPreview.style.display = "block";
    dropzoneExtract.querySelector(".dropzone-content").style.display = "none";

    setExtractMethod(res.method);
    if (res.method === "lsb" && res.private_key_pem) {
      extractRsaInput.value = res.private_key_pem;
    } else if (res.method === "dct") {
      extractDctPassphrase.value = dctPassphrase.value.trim();
    }
  }

  btnRunExtract.addEventListener("click", async () => {
    if (!extractImage) {
      alert("Загрузите изображение с водяным знаком для извлечения.");
      return;
    }

    extractResultCard.style.display = "none";
    extractErrorAlert.style.display = "none";
    btnRunExtract.disabled = true;

    try {
      const res = await api.extract({
        imageData: extractImage,
        method: state.extractMethod,
        privateKeyPem: extractRsaInput.value.trim(),
        passphrase: extractDctPassphrase.value.trim(),
      });

      extractResultCard.style.display = "block";
      extractResultText.textContent = "";

      // Анимация появления текста
      const text = res.message;
      let i = 0;
      const timer = setInterval(() => {
        extractResultText.textContent += text[i];
        i++;
        if (i >= text.length) clearInterval(timer);
      }, 20);
    } catch (err) {
      extractErrorAlert.style.display = "block";
      extractErrorAlert.textContent = `Ошибка: ${err.message}`;
    } finally {
      btnRunExtract.disabled = false;
    }
  });

  // -------------------------------------------------------------
  // TAB 3: Атаки (Attack)
  // -------------------------------------------------------------
  const attackSourceImg = document.getElementById("attack-source-img");
  const attackResultImg = document.getElementById("attack-result-img");
  const attackTypeBtns = document.querySelectorAll(".attack-type-btn");
  const attackParamControls = document.getElementById("attack-param-controls");
  const btnRunAttack = document.getElementById("btn-run-attack");
  const attackStatusBadge = document.getElementById("attack-status-badge");
  const berBarLsb = document.getElementById("ber-bar-lsb");
  const berBarDct = document.getElementById("ber-bar-dct");
  const berTextLsb = document.getElementById("ber-text-lsb");
  const berTextDct = document.getElementById("ber-text-dct");
  const attackRecoveredBox = document.getElementById("attack-recovered-box");
  const attackRecoveredMsg = document.getElementById("attack-recovered-msg");

  let attackTargetImage = null;

  function prepareAttackWithEmbedResult(res) {
    attackTargetImage = res.watermarked_image;
    attackSourceImg.src = attackTargetImage;
    attackResultImg.src = attackTargetImage;
  }

  attackTypeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      attackTypeBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const type = btn.getAttribute("data-attack");
      state.attackType = type;
      renderAttackParamControls(type);
    });
  });

  function renderAttackParamControls(type) {
    if (type === "jpeg") {
      attackParamControls.innerHTML = `
        <div class="form-group">
          <label class="form-label">Качество JPEG (Quality): <span class="range-val" id="attack-val">75</span></label>
          <input type="range" id="attack-slider" min="10" max="95" value="75" class="range-slider" />
        </div>
      `;
    } else if (type === "noise") {
      attackParamControls.innerHTML = `
        <div class="form-group">
          <label class="form-label">Шум Гаусса (Сигма σ): <span class="range-val" id="attack-val">10</span></label>
          <input type="range" id="attack-slider" min="1" max="40" value="10" class="range-slider" />
        </div>
      `;
    } else if (type === "blur") {
      attackParamControls.innerHTML = `
        <div class="form-group">
          <label class="form-label">Радиус размытия (Blur Radius): <span class="range-val" id="attack-val">1.0</span> px</label>
          <input type="range" id="attack-slider" min="0.5" max="4.0" step="0.5" value="1.0" class="range-slider" />
        </div>
      `;
    } else if (type === "resize") {
      attackParamControls.innerHTML = `
        <div class="form-group">
          <label class="form-label">Масштаб сжатия (Scale): <span class="range-val" id="attack-val">75</span>%</label>
          <input type="range" id="attack-slider" min="30" max="90" value="75" class="range-slider" />
        </div>
      `;
    }

    const slider = document.getElementById("attack-slider");
    const valDisplay = document.getElementById("attack-val");
    if (slider && valDisplay) {
      slider.addEventListener("input", (e) => (valDisplay.textContent = e.target.value));
    }
  }

  renderAttackParamControls("jpeg");

  btnRunAttack.addEventListener("click", async () => {
    if (!attackTargetImage) {
      if (state.lastEmbedResult) {
        attackTargetImage = state.lastEmbedResult.watermarked_image;
      } else {
        alert("Сначала внедрите водяной знак во вкладке «Внедрить» или загрузите изображение.");
        return;
      }
    }

    const slider = document.getElementById("attack-slider");
    const val = parseFloat(slider ? slider.value : 75);

    const params = {};
    if (state.attackType === "jpeg") params.quality = val;
    if (state.attackType === "noise") params.sigma = val;
    if (state.attackType === "blur") params.radius = val;
    if (state.attackType === "resize") params.percent = val;

    btnRunAttack.disabled = true;

    try {
      const res = await api.attack({
        imageData: attackTargetImage,
        attackType: state.attackType,
        params,
        method: state.lastEmbedResult ? state.lastEmbedResult.method : state.embedMethod,
        originalLsbBits: state.lastEmbedResult ? state.lastEmbedResult.raw_bits_sample : null,
        originalDctBits: state.lastEmbedResult ? state.lastEmbedResult.raw_bits_sample : null,
        passphrase: dctPassphrase.value.trim(),
        privateKeyPem: state.lastEmbedResult ? state.lastEmbedResult.private_key_pem : "",
      });

      attackResultImg.src = res.attacked_image;

      // Статус Жив / Разрушен
      const isAlive = (res.status_text === "знак жив");
      attackStatusBadge.className = `badge-status ${isAlive ? "badge-alive" : "badge-destroyed"}`;
      attackStatusBadge.textContent = isAlive ? "✓ Знак жив" : "✗ Знак разрушен";

      // BER гистограмма
      const lsbBer = res.lsb_ber !== null ? res.lsb_ber : (isAlive && res.method === "lsb" ? 0.0 : 0.48);
      const dctBer = res.dct_ber !== null ? res.dct_ber : (isAlive && res.method === "dct" ? 0.02 : 0.04);

      berBarLsb.style.width = `${Math.min(100, Math.round(lsbBer * 100))}%`;
      berTextLsb.textContent = `${(lsbBer * 100).toFixed(1)}%`;

      berBarDct.style.width = `${Math.min(100, Math.round(dctBer * 100))}%`;
      berTextDct.textContent = `${(dctBer * 100).toFixed(1)}%`;

      // Расшифрованное сообщение
      if (res.recovered_message) {
        attackRecoveredBox.style.display = "block";
        attackRecoveredMsg.textContent = res.recovered_message;
      } else {
        attackRecoveredBox.style.display = "none";
      }
    } catch (err) {
      alert(`Ошибка выполнения атаки: ${err.message}`);
    } finally {
      btnRunAttack.disabled = false;
    }
  });

  // Автозагрузка сэмпла при старте
  api.getSampleImages().then((res) => {
    const cover = res.samples.find((s) => s.id === "cover");
    if (cover) {
      state.coverImage = cover.url;
      coverPreview.src = cover.url;
      coverPreview.style.display = "block";
      dropzoneCover.querySelector(".dropzone-content").style.display = "none";
      if (!attackTargetImage && attackSourceImg && attackResultImg) {
        attackTargetImage = cover.url;
        attackSourceImg.src = cover.url;
        attackResultImg.src = cover.url;
      }
      updateCapacityMeter();
    }
  });

  return {
    getState: () => ({
      ...state,
      attackTargetImage,
      message: messageInput ? messageInput.value : "",
      passphrase: dctPassphrase ? dctPassphrase.value : "",
      strength: dctStrengthSlider ? parseFloat(dctStrengthSlider.value) : 35.0,
    }),
  };
}

function initBeforeAfterSlider() {
  const container = document.getElementById("compare-slider");
  const divider = document.getElementById("slider-divider");
  const afterLayer = document.getElementById("slider-layer-after");
  if (!container || !divider || !afterLayer) return;

  let isDragging = false;

  function move(x) {
    const rect = container.getBoundingClientRect();
    let pos = (x - rect.left) / rect.width;
    pos = Math.max(0.02, Math.min(0.98, pos));
    const pct = `${pos * 100}%`;
    divider.style.left = pct;
    afterLayer.style.width = pct;
  }

  container.addEventListener("mousedown", (e) => {
    isDragging = true;
    move(e.clientX);
  });
  window.addEventListener("mousemove", (e) => {
    if (isDragging) move(e.clientX);
  });
  window.addEventListener("mouseup", () => (isDragging = false));

  container.addEventListener("touchstart", (e) => {
    isDragging = true;
    move(e.touches[0].clientX);
  }, { passive: true });
  window.addEventListener("touchmove", (e) => {
    if (isDragging) move(e.touches[0].clientX);
  }, { passive: true });
  window.addEventListener("touchend", () => (isDragging = false));
}
