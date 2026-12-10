"""Модуль блочного и поточного шифрования изображений (ECB, CBC, CTR).

Демонстрирует классическую уязвимость режима ECB (утечка визуальной структуры
и паттернов) в сравнении с режимами CBC и CTR.
Вычисляет энтропию Шеннона, корреляцию смежных пикселей и гистограммы распределения яркостей.
"""

from __future__ import annotations
import io
import math
import base64
import numpy as np
from PIL import Image
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad


def shannon_entropy(image_array: np.ndarray) -> float:
    """Вычисляет информационную энтропию Шеннона (бит на байт) для изображения.

    Идеальный шум / идеальный шифр: 8.0 бит/пиксель.
    Формула: H = - sum(p_i * log2(p_i)).
    """
    flat = image_array.flatten()
    total_pixels = flat.size
    if total_pixels == 0:
        return 0.0

    counts = np.bincount(flat, minlength=256)
    probabilities = counts[counts > 0] / total_pixels
    entropy = -float(np.sum(probabilities * np.log2(probabilities)))
    return round(entropy, 4)


def adjacent_pixel_correlation(image_array: np.ndarray) -> float:
    """Вычисляет коэффициент корреляции Пирсона между соседними по горизонтали пикселями.

    В реальных изображениях r ~ 0.92-0.98 (высокая избыточность).
    В надежно зашифрованном изображении (CBC, CTR) r ~ 0.00 (+-0.01).
    Формула: cov(x, y) / (std(x) * std(y)).
    """
    # Преобразуем в grayscale если RGB
    if image_array.ndim == 3:
        gray = (
            0.299 * image_array[:, :, 0]
            + 0.587 * image_array[:, :, 1]
            + 0.114 * image_array[:, :, 2]
        ).astype(np.float64)
    else:
        gray = image_array.astype(np.float64)

    # Пары (x_i, x_{i+1}) по горизонтали
    x = gray[:, :-1].flatten()
    y = gray[:, 1:].flatten()

    if x.size == 0 or np.std(x) == 0 or np.std(y) == 0:
        return 0.0

    mean_x = np.mean(x)
    mean_y = np.mean(y)

    cov = np.mean((x - mean_x) * (y - mean_y))
    std_x = np.std(x)
    std_y = np.std(y)

    corr = float(cov / (std_x * std_y))
    return round(corr, 4)


def compute_histogram_bins(image_array: np.ndarray, bins: int = 64) -> list[int]:
    """Строит компактную гистограмму распределения яркостей (число пикселей по корзинам)."""
    if image_array.ndim == 3:
        gray = (
            0.299 * image_array[:, :, 0]
            + 0.587 * image_array[:, :, 1]
            + 0.114 * image_array[:, :, 2]
        ).astype(np.uint8)
    else:
        gray = image_array.astype(np.uint8)

    counts, _ = np.histogram(gray, bins=bins, range=(0, 256))
    return [int(c) for c in counts]


def encrypt_image_mode(
    img: Image.Image, mode: str = "ecb", key: bytes | None = None
) -> dict:
    """Шифрует сырые байты пикселей RGB изображения алгоритмом AES-128/256 в режиме ECB, CBC или CTR.

    Возвращает:
        base64_encrypted: Data URL зашифрованного изображения в формате PNG
        entropy: энтропия зашифрованного изображения
        correlation: корреляция соседних пикселей
        histogram: гистограмма (64 бина)
    """
    img_rgb = img.convert("RGB")
    width, height = img_rgb.size
    raw_pixels = np.array(img_rgb, dtype=np.uint8)
    pixel_bytes = raw_pixels.tobytes()
    orig_length = len(pixel_bytes)

    # Фиксированный или случайный 128-битный ключ AES
    if key is None:
        key = b"\x2b\x7e\x15\x16\x28\xae\xd2\xa6\xab\xf7\x15\x88\x09\xcf\x4f\x3c"

    mode_lower = mode.lower()
    if mode_lower == "ecb":
        # В ECB каждый блок шифруется независимо: одинаковые пиксели дают одинаковый шифртекст!
        cipher = AES.new(key, AES.MODE_ECB)
        padded = pad(pixel_bytes, AES.block_size)
        encrypted_raw = cipher.encrypt(padded)[:orig_length]
    elif mode_lower == "cbc":
        # В CBC каждый блок XOR-ится с предыдущим шифртекстом; IV случаен
        iv = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
        cipher = AES.new(key, AES.MODE_CBC, iv=iv)
        padded = pad(pixel_bytes, AES.block_size)
        encrypted_raw = cipher.encrypt(padded)[:orig_length]
    elif mode_lower == "ctr":
        # В CTR счетчик инкрементируется для каждого блока, паддинг не требуется
        nonce = b"\x00\x11\x22\x33\x44\x55\x66\x77"
        cipher = AES.new(key, AES.MODE_CTR, nonce=nonce)
        encrypted_raw = cipher.encrypt(pixel_bytes)
    else:
        raise ValueError(f"Неподдерживаемый режим шифрования: {mode}")

    # Воссоздаем изображение из зашифрованных байт
    enc_array = np.frombuffer(encrypted_raw, dtype=np.uint8).reshape((height, width, 3))
    enc_pil = Image.fromarray(enc_array, mode="RGB")

    buf = io.BytesIO()
    enc_pil.save(buf, format="PNG")
    b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")

    return {
        "mode": mode_lower.upper(),
        "image_data": f"data:image/png;base64,{b64_str}",
        "entropy": shannon_entropy(enc_array),
        "correlation": adjacent_pixel_correlation(enc_array),
        "histogram": compute_histogram_bins(enc_array),
    }
