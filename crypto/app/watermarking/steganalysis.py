"""Модуль стеганоанализа для обнаружения LSB-встраивания.

Реализует:
1. Извлечение усиленной черно-белой битовой плоскости LSB (Bit-Plane Extraction).
2. Статистический критерий хи-квадрат (χ²) на парах значений (Pairs of Values, PoV)
   по методу Вестфельда и Пфитцмана (Westfeld & Pfitzmann, 1999).
"""

from __future__ import annotations
import io
import base64
import numpy as np
from PIL import Image
from scipy.special import gammaincc

from app.crypto.hybrid import encrypt_lsb_hybrid, encrypt_dct_symmetric
from app.watermarking.lsb import embed_lsb
from app.watermarking.dct import embed_dct, DEFAULT_STRENGTH, DEFAULT_PAYLOAD_REPETITION


def _gray_array_to_png_b64(gray: np.ndarray) -> str:
    """Кодирует 2D uint8 массив в Base64 PNG Data URL."""
    pil_img = Image.fromarray(gray, mode="L")
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{b64}"


def extract_lsb_bitplane(image_rgb: np.ndarray) -> tuple[str, str]:
    """Возвращает усиленную черно-белую плоскость младших бит (0 -> 0, 1 -> 255).

    Возвращает кортеж:
    - полный кадр битовой плоскости (канал R LSB)
    - увеличенную (4x NEAREST) верхнюю область 128x128, где начинается поток LSB.
    """
    lsb_plane = ((image_rgb[:, :, 0] & 1) * 255).astype(np.uint8)
    full_b64 = _gray_array_to_png_b64(lsb_plane)

    # Увеличенный фрагмент верхнего левого угла (или шириной до 128 px) для наглядности
    h, w = lsb_plane.shape
    crop_h = min(128, h)
    crop_w = min(128, w)
    crop_pil = Image.fromarray(lsb_plane[:crop_h, :crop_w], mode="L")
    zoom_pil = crop_pil.resize((crop_w * 4, crop_h * 4), Image.Resampling.NEAREST)
    buf = io.BytesIO()
    zoom_pil.save(buf, format="PNG")
    zoom_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("utf-8")

    return full_b64, zoom_b64


def _pov_chi_square_slice(vals: np.ndarray) -> tuple[float, int, float]:
    """Вычисляет критерий χ² по парам значений (2k, 2k+1) на одном срезе байт."""
    hist = np.bincount(vals, minlength=256).astype(np.float64)
    even = hist[0::2]
    odd = hist[1::2]
    total = even + odd

    # Фильтруем пары с достаточной статистикой (>= 5 наблюдений), иначе фолбек > 0
    mask = total >= 5.0
    if np.count_nonzero(mask) == 0:
        mask = total > 0.0

    k = int(np.count_nonzero(mask))
    if k == 0:
        return 0.0, 0, 0.0

    chi2 = float(np.sum(((even[mask] - odd[mask]) ** 2) / total[mask]))
    p_value = float(gammaincc(k / 2.0, chi2 / 2.0))
    return chi2, k, p_value


def chi_square_pov_test(image_rgb: np.ndarray) -> dict:
    """Критерий χ² (Pairs of Values) оценки вероятности наличия LSB-стеганографии.

    Поскольку последовательное LSB-встраивание начинается с первых пикселей
    (после 32-битного заголовка длины идет равномерно распределенный шифртекст),
    сканируем начальные окна 1024, 1536, 2048 значений.
    В чистом изображении и DCT частоты (2k, 2k+1) не выровнены (p ≈ 0),
    а при LSB-встраивании разность стремится к нулю (p > 0.05).
    """
    flat = image_rgb.reshape(-1)
    offset = 32 if len(flat) > 1056 else 0
    windows = [w for w in (1024, 1536, 2048) if offset + w <= len(flat)]
    if not windows:
        windows = [len(flat) - offset]

    candidates = []
    for w in windows:
        chi2, df, p_val = _pov_chi_square_slice(flat[offset : offset + w])
        candidates.append((chi2, df, p_val))

    best_chi2, best_df, best_p = max(candidates, key=lambda x: x[2])
    best_p = max(0.0, min(1.0, best_p))

    return {
        "chi2": round(best_chi2, 2),
        "df": best_df,
        "p_value": round(best_p, 4),
        "probability_pct": round(best_p * 100.0, 1),
        "lsb_detected": bool(best_p >= 0.05),
    }


def analyze_steganalysis(
    cover_arr: np.ndarray,
    watermarked_arr: np.ndarray | None = None,
    target_mode: str = "lsb",
    message: str = "Steganalysis Test 2026",
    passphrase: str = "wmlab-test",
) -> dict:
    """Проводит полный стеганоанализ: битовые плоскости и тест χ² (PoV) для оригинала, LSB и DCT."""
    from app.watermarking.attacks import _fit_message_to_dct_capacity

    cover_bp, cover_zoom = extract_lsb_bitplane(cover_arr)
    cover_chi = chi_square_pov_test(cover_arr)

    msg = _fit_message_to_dct_capacity(cover_arr, message)
    phrase = (passphrase or "").strip() or "wmlab-test"

    # Готовим LSB-стего и DCT-стего (используем переданное изображение для активного метода, если оно есть)
    if watermarked_arr is not None and target_mode == "lsb":
        lsb_arr = watermarked_arr
    else:
        p_lsb, _ = encrypt_lsb_hybrid(msg)
        lsb_arr, _ = embed_lsb(cover_arr, p_lsb)

    if watermarked_arr is not None and target_mode == "dct":
        dct_arr = watermarked_arr
    else:
        p_dct = encrypt_dct_symmetric(msg, phrase)
        dct_arr, _ = embed_dct(
            cover_arr, p_dct, strength=DEFAULT_STRENGTH, repetition=DEFAULT_PAYLOAD_REPETITION
        )

    lsb_bp, lsb_zoom = extract_lsb_bitplane(lsb_arr)
    lsb_chi = chi_square_pov_test(lsb_arr)

    dct_bp, dct_zoom = extract_lsb_bitplane(dct_arr)
    dct_chi = chi_square_pov_test(dct_arr)

    if watermarked_arr is not None and target_mode == "uploaded":
        wm_bp, wm_zoom = extract_lsb_bitplane(watermarked_arr)
        wm_chi = chi_square_pov_test(watermarked_arr)
    elif target_mode == "dct":
        wm_bp, wm_zoom, wm_chi = dct_bp, dct_zoom, dct_chi
    else:
        wm_bp, wm_zoom, wm_chi = lsb_bp, lsb_zoom, lsb_chi

    return {
        "cover_bitplane": cover_bp,
        "cover_bitplane_zoom": cover_zoom,
        "watermarked_bitplane": wm_bp,
        "watermarked_bitplane_zoom": wm_zoom,
        "cover_chi2": cover_chi,
        "watermarked_chi2": wm_chi,
        "lsb_chi2": lsb_chi,
        "dct_chi2": dct_chi,
        "lsb_bitplane": lsb_bp,
        "dct_bitplane": dct_bp,
    }
