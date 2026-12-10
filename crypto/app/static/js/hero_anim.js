/**
 * WaterMark Lab — Hero Pixel & Bit Flip Animation
 * Показывает потоковую передачу бит и переключение LSB младшего бита в каналах RGB.
 */

export function initHeroAnimation() {
  const streamEl = document.getElementById("hero-stream-bits");
  const pixelGrid = document.getElementById("hero-pixel-grid");
  if (!streamEl || !pixelGrid) return;

  // Пример битового потока ASCII текста "Crypto 2026"
  const messageBits = [
    0, 1, 0, 0, 0, 0, 1, 1, // 'C'
    0, 1, 1, 1, 0, 0, 1, 0, // 'r'
    0, 1, 1, 1, 1, 0, 0, 1, // 'y'
    0, 1, 1, 1, 0, 0, 0, 0, // 'p'
  ];

  // Три цветовых канала пикселя
  const channels = [
    { name: "Красный (R)", baseVal: 218, currentBit: 0, color: [218, 142, 98] },
    { name: "Зеленый (G)", baseVal: 142, currentBit: 1, color: [218, 142, 98] },
    { name: "Синий (B)", baseVal: 98, currentBit: 0, color: [218, 142, 98] },
  ];

  let bitIndex = 0;

  function toBinary8(num) {
    return (num >>> 0).toString(2).padStart(8, "0");
  }

  function renderChannels() {
    pixelGrid.innerHTML = "";

    channels.forEach((ch, idx) => {
      const origVal = (ch.baseVal & 0xfe);
      const newVal = origVal | ch.currentBit;
      const binStr = toBinary8(newVal);
      const msbPart = binStr.slice(0, 7);
      const lsbPart = binStr.slice(7);

      const card = document.createElement("div");
      card.className = "pixel-card";
      card.innerHTML = `
        <div class="pixel-header">
          <span class="pixel-channel-name">${ch.name}</span>
          <div class="pixel-swatch" id="swatch-${idx}" style="background-color: rgb(${ch.color[0]}, ${ch.color[1]}, ${ch.color[2]});"></div>
        </div>
        <div class="pixel-decimal-change">
          <span>${origVal}</span>
          <span class="pixel-arrow">→</span>
          <span style="color: var(--magenta);">${newVal}</span>
        </div>
        <div class="pixel-binary-row">
          <span class="bit-cell">${msbPart}</span>
          <span class="bit-cell bit-lsb">[${lsbPart}]</span>
        </div>
      `;
      pixelGrid.appendChild(card);
    });
  }

  function updateStreamText() {
    const visibleWindow = 24;
    let streamStr = "";
    for (let i = 0; i < visibleWindow; i++) {
      const idx = (bitIndex + i) % messageBits.length;
      if (i === 0) {
        streamStr += `[${messageBits[idx]}] `;
      } else {
        streamStr += `${messageBits[idx]} `;
      }
    }
    streamEl.textContent = streamStr;
  }

  function tick() {
    const nextBit = messageBits[bitIndex % messageBits.length];
    const targetChannelIdx = bitIndex % channels.length;

    const ch = channels[targetChannelIdx];
    ch.currentBit = nextBit;

    // Обновляем цвет с учетом модификации
    const updatedVal = (ch.baseVal & 0xfe) | nextBit;
    if (targetChannelIdx === 0) ch.color[0] = updatedVal;
    if (targetChannelIdx === 1) ch.color[1] = updatedVal;
    if (targetChannelIdx === 2) ch.color[2] = updatedVal;

    renderChannels();
    updateStreamText();

    bitIndex++;
  }

  // Начальная отрисовка
  renderChannels();
  updateStreamText();

  // Интервал зацикленной анимации
  const intervalId = setInterval(tick, 1400);
  return () => clearInterval(intervalId);
}
