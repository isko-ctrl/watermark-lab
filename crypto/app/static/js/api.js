/**
 * WaterMark Lab — API Client Module (ES Modules)
 */

async function handleResponse(response) {
  if (!response.ok) {
    let errorMsg = `Ошибка сервера (${response.status})`;
    try {
      const errJson = await response.json();
      if (errJson && errJson.detail !== undefined && errJson.detail !== null) {
        if (typeof errJson.detail === "string") {
          errorMsg = errJson.detail;
        } else if (Array.isArray(errJson.detail)) {
          errorMsg = errJson.detail
            .map((e) => (typeof e === "string" ? e : e.msg || JSON.stringify(e)))
            .join("; ");
        } else {
          errorMsg = JSON.stringify(errJson.detail);
        }
      }
    } catch (_) {
      // Игнорируем ошибку парсинга JSON
    }
    throw new Error(errorMsg);
  }
  return await response.json();
}

export const api = {
  /**
   * Внедрение водяного знака (LSB или DCT)
   */
  async embed({ imageData, message, method = "lsb", strength = 35.0, passphrase = "" }) {
    const res = await fetch("/api/embed", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_data: imageData,
        message,
        method,
        strength: parseFloat(strength),
        passphrase,
      }),
    });
    return handleResponse(res);
  },

  /**
   * Извлечение и расшифрование полезной нагрузки
   */
  async extract({ imageData, method = "lsb", privateKeyPem = "", passphrase = "" }) {
    const res = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_data: imageData,
        method,
        private_key_pem: privateKeyPem,
        passphrase,
      }),
    });
    return handleResponse(res);
  },

  /**
   * Симуляция атаки (JPEG, шум, размытие, масштабирование)
   */
  async attack({
    imageData,
    attackType,
    params,
    method = "lsb",
    originalLsbBits = null,
    originalDctBits = null,
    passphrase = "",
    privateKeyPem = "",
  }) {
    const res = await fetch("/api/attack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_data: imageData,
        attack_type: attackType,
        params,
        method,
        original_lsb_bits: originalLsbBits,
        original_dct_bits: originalDctBits,
        passphrase,
        private_key_pem: privateKeyPem,
      }),
    });
    return handleResponse(res);
  },

  /**
   * Блочное шифрование изображений (ECB, CBC, CTR)
   */
  async encryptImage({ imageData, mode = "ecb" }) {
    const res = await fetch("/api/encrypt-image", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_data: imageData,
        mode,
      }),
    });
    return handleResponse(res);
  },

  /**
   * Расчет точной теоретической емкости
   */
  async getCapacity(width = 512, height = 512, method = "dct", strength = 35.0) {
    const res = await fetch(
      `/api/capacity?width=${width}&height=${height}&method=${method}&strength=${strength}`
    );
    return handleResponse(res);
  },

  /**
   * Получение встроенных сэмплов
   */
  async getSampleImages() {
    const res = await fetch("/api/sample-images");
    return handleResponse(res);
  },

  /**
   * Серия из 11 атак для сравнения LSB и DCT (Phase 1a)
   */
  async attackSuite({ imageData, message, passphrase = "wmlab-test", strength = 35.0 }) {
    const res = await fetch("/api/attack-suite", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_data: imageData,
        message,
        passphrase,
        strength: parseFloat(strength),
      }),
    });
    return handleResponse(res);
  },

  /**
   * Замер PSNR и BER при изменении силы DCT (Phase 1b)
   */
  async strengthSweep({ imageData, message, passphrase = "wmlab-test" }) {
    const res = await fetch("/api/strength-sweep", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_data: imageData,
        message,
        passphrase,
      }),
    });
    return handleResponse(res);
  },
};
