"""Метрики искажения изображений: MSE, PSNR, SSIM и генерация разностного изображения."""

from __future__ import annotations
import io
import base64
import numpy as np
from PIL import Image

try:
    from skimage.metrics import structural_similarity as ssim_fn

    def compute_ssim(img1: np.ndarray, img2: np.ndarray) -> float:
        score = ssim_fn(img1, img2, channel_axis=2, data_range=255)
        return round(float(score), 4)
except ImportError:
    # Аналитическая реализация индекса структурного сходства SSIM (Wang et al., 2004)
    def compute_ssim(img1: np.ndarray, img2: np.ndarray) -> float:
        c1 = (0.01 * 255.0) ** 2
        c2 = (0.03 * 255.0) ** 2
        i1 = img1.astype(np.float64)
        i2 = img2.astype(np.float64)

        channels = i1.shape[2] if i1.ndim == 3 else 1
        scores = []
        for c in range(channels):
            x = i1[:, :, c] if i1.ndim == 3 else i1
            y = i2[:, :, c] if i2.ndim == 3 else i2

            mu_x = np.mean(x)
            mu_y = np.mean(y)
            sigma_x_sq = np.var(x)
            sigma_y_sq = np.var(y)
            sigma_xy = np.mean((x - mu_x) * (y - mu_y))

            num = (2.0 * mu_x * mu_y + c1) * (2.0 * sigma_xy + c2)
            den = (mu_x**2 + mu_y**2 + c1) * (sigma_x_sq + sigma_y_sq + c2)
            scores.append(num / den if den != 0 else 1.0)

        return round(float(np.mean(scores)), 4)


def compute_mse(img1: np.ndarray, img2: np.ndarray) -> float:
    """Среднеквадратичная ошибка (Mean Squared Error).

    MSE = 1/(H*W*C) * sum((I1 - I2)^2).
    """
    return float(np.mean((img1.astype(np.float64) - img2.astype(np.float64)) ** 2))


def compute_psnr(img1: np.ndarray, img2: np.ndarray) -> float:
    """Пиковое отношение сигнала к шуму (Peak Signal-to-Noise Ratio) в децибелах (дБ).

    PSNR = 20 * log10(255 / sqrt(MSE)).
    При отсутствии искажений возвращается 100.0 дБ.
    """
    mse = compute_mse(img1, img2)
    if mse == 0:
        return 100.0
    psnr = 20.0 * np.log10(255.0 / np.sqrt(mse))
    return round(float(psnr), 2)


def generate_difference_image(img1: np.ndarray, img2: np.ndarray, amplify: int = 255) -> str:
    """Генерирует разностное изображение с усилением различий (x255).

    Позволяет визуализировать скрытые биты LSB или возмущения блоков DCT.
    Возвращает строку base64 PNG data URL.
    """
    diff = np.abs(img1.astype(np.int16) - img2.astype(np.int16))
    diff_amplified = np.clip(diff * amplify, 0, 255).astype(np.uint8)

    diff_pil = Image.fromarray(diff_amplified, mode="RGB")
    buf = io.BytesIO()
    diff_pil.save(buf, format="PNG")
    b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{b64_str}"


def compute_all_metrics(
    original_arr: np.ndarray, watermarked_arr: np.ndarray
) -> dict:
    """Вычисляет полный набор метрик качества и разностное изображение."""
    mse = round(compute_mse(original_arr, watermarked_arr), 4)
    psnr = compute_psnr(original_arr, watermarked_arr)
    ssim_val = compute_ssim(original_arr, watermarked_arr)
    diff_data = generate_difference_image(original_arr, watermarked_arr, amplify=255)

    return {
        "mse": mse,
        "psnr": psnr,
        "ssim": ssim_val,
        "difference_image": diff_data,
    }
