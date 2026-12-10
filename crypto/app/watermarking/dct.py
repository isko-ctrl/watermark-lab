"""Модуль стеганографии методом квантования коэффициентов DCT (дискретно-косинусного преобразования).

Работает в канале яркости Y (YCbCr), разбивая изображение на блоки 8x8.
Внедряет один бит на блок посредством взаимного соотношения коэффициентов (2,1) и (1,2).
Использует чередование (interleaving) и мажоритарное голосование с повторением R раз
для высокой устойчивости к сжатию JPEG (качество 75+) и шумам.
"""

from __future__ import annotations
import struct
import numpy as np
from app.watermarking.lsb import bytes_to_bits, bits_to_bytes

# Повторение заголовка (16 бит длины) для максимальной надежности
HEADER_REPETITION = 21
# Стандартное повторение полезной нагрузки
DEFAULT_PAYLOAD_REPETITION = 5
# Дефолтная сила возмущения коэффициентов (delta)
DEFAULT_STRENGTH = 35.0

# ---------------------------------------------------------------------
# Точная матричная реализация 2D ортонормированного DCT-II / IDCT-II 8x8
# T[u, x] = alpha(u) * cos((2x + 1) * u * pi / 16)
# ---------------------------------------------------------------------
_T_8x8 = np.zeros((8, 8), dtype=np.float64)
for _u in range(8):
    _alpha = 1.0 / np.sqrt(8.0) if _u == 0 else np.sqrt(2.0 / 8.0)
    for _x in range(8):
        _T_8x8[_u, _x] = _alpha * np.cos((2.0 * _x + 1.0) * _u * np.pi / 16.0)

# Пробуем импортировать scipy, если установлен
try:
    from scipy.fftpack import dct as _scipy_dct, idct as _scipy_idct

    def dct2(block: np.ndarray) -> np.ndarray:
        return _scipy_dct(_scipy_dct(block.T, norm="ortho").T, norm="ortho")

    def idct2(block: np.ndarray) -> np.ndarray:
        return _scipy_idct(_scipy_idct(block.T, norm="ortho").T, norm="ortho")
except ImportError:
    # Аналитически точный матричный эквивалент D = T @ B @ T^T
    def dct2(block: np.ndarray) -> np.ndarray:
        return _T_8x8 @ block @ _T_8x8.T

    def idct2(block: np.ndarray) -> np.ndarray:
        return _T_8x8.T @ block @ _T_8x8


def rgb_to_ycbcr(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Преобразует RGB изображение (H, W, 3) [0..255] в каналы Y, Cb, Cr (float64)."""
    r = rgb[:, :, 0].astype(np.float64)
    g = rgb[:, :, 1].astype(np.float64)
    b = rgb[:, :, 2].astype(np.float64)

    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = -0.168736 * r - 0.331264 * g + 0.5 * b + 128.0
    cr = 0.5 * r - 0.418688 * g - 0.081312 * b + 128.0
    return y, cb, cr


def ycbcr_to_rgb(y: np.ndarray, cb: np.ndarray, cr: np.ndarray) -> np.ndarray:
    """Преобразует Y, Cb, Cr обратно в RGB uint8 [0..255]."""
    cb_shift = cb - 128.0
    cr_shift = cr - 128.0

    r = y + 1.402 * cr_shift
    g = y - 0.344136 * cb_shift - 0.714136 * cr_shift
    b = y + 1.772 * cb_shift

    rgb = np.stack([r, g, b], axis=-1)
    return np.clip(np.round(rgb), 0, 255).astype(np.uint8)


def get_dct_capacity(
    height: int,
    width: int,
    repetition: int = DEFAULT_PAYLOAD_REPETITION,
    header_rep: int = HEADER_REPETITION,
) -> dict:
    """Рассчитывает емкость изображения в режиме DCT для заданного разрешения."""
    n_blocks_y = height // 8
    n_blocks_x = width // 8
    total_blocks = n_blocks_y * n_blocks_x

    header_blocks = 16 * header_rep
    available_payload_blocks = max(0, total_blocks - header_blocks)

    max_payload_bits = available_payload_blocks // repetition
    max_payload_bytes = max_payload_bits // 8

    # Для AES-GCM 12 байт nonce + 16 байт tag = 28 байт накладных расходов
    max_message_chars = max(0, max_payload_bytes - 28)

    return {
        "total_blocks": total_blocks,
        "header_blocks": header_blocks,
        "available_blocks": available_payload_blocks,
        "max_payload_bytes": max_payload_bytes,
        "max_message_chars": max_message_chars,
        "repetition": repetition,
    }


def embed_dct(
    cover_rgb: np.ndarray,
    payload: bytes,
    strength: float = DEFAULT_STRENGTH,
    repetition: int = DEFAULT_PAYLOAD_REPETITION,
) -> tuple[np.ndarray, dict]:
    """Внедрение водяного знака в DCT область канала Y:
    1. Изображение разбивается на сетку непересекающихся блоков 8x8.
    2. Длина payload (uint16) кодируется с HEADER_REPETITION повторениями с перемежением.
    3. Полезная нагрузка кодируется с repetition повторениями с чередованием (interleaving).
    4. В каждом блоке вычисляется DCT, и модулируются коэффициенты (2,1) и (1,2):
       - бит 0: D[2,1] - D[1,2] >= strength
       - бит 1: D[1,2] - D[2,1] >= strength
    """
    height, width, _ = cover_rgb.shape
    cap = get_dct_capacity(height, width, repetition=repetition)

    if len(payload) > cap["max_payload_bytes"]:
        raise ValueError(
            f"Размер данных ({len(payload)} байт) превышает максимальную емкость DCT для данного разрешения ({cap['max_payload_bytes']} байт). "
            f"Увеличьте размер изображения или сократите текст сообщения."
        )

    y, cb, cr = rgb_to_ycbcr(cover_rgb)
    n_blocks_y = height // 8
    n_blocks_x = width // 8
    total_blocks = n_blocks_y * n_blocks_x

    # Формируем биты заголовка (16 бит длины)
    length_header = struct.pack(">H", len(payload))
    header_bits = bytes_to_bits(length_header)  # 16 бит
    header_total_blocks = 16 * HEADER_REPETITION

    # Формируем биты полезной нагрузки
    payload_bits = bytes_to_bits(payload)
    n_payload_bits = len(payload_bits)
    payload_total_blocks = n_payload_bits * repetition

    if header_total_blocks + payload_total_blocks > total_blocks:
        raise ValueError("Недостаточно блоков 8x8 для размещения полезной нагрузки.")

    # Размещаем биты в блоки:
    # 1. Заголовок: interleaved r * 16 + i
    block_bits = {}
    for i in range(16):
        bit_val = header_bits[i]
        for r in range(HEADER_REPETITION):
            idx = r * 16 + i
            block_bits[idx] = bit_val

    # 2. Полезная нагрузка: interleaved r * n_payload_bits + j, сдвинутые после заголовка
    start_offset = header_total_blocks
    for j in range(n_payload_bits):
        bit_val = payload_bits[j]
        for r in range(repetition):
            idx = start_offset + r * n_payload_bits + j
            block_bits[idx] = bit_val

    # Проходим по блокам и модифицируем коэффициенты
    y_mod = y.copy()
    delta = float(strength)

    for block_idx, target_bit in block_bits.items():
        by = block_idx // n_blocks_x
        bx = block_idx % n_blocks_x
        r_start = by * 8
        c_start = bx * 8

        block = y_mod[r_start : r_start + 8, c_start : c_start + 8]
        dct_block = dct2(block)

        c1 = dct_block[2, 1]
        c2 = dct_block[1, 2]
        diff = c1 - c2

        if target_bit == 0:
            # Требуется: c1 - c2 >= delta
            if diff < delta:
                corr = (delta - diff) / 2.0
                c1 += corr
                c2 -= corr
        else:
            # Требуется: c2 - c1 >= delta, то есть c1 - c2 <= -delta
            if diff > -delta:
                corr = (diff + delta) / 2.0
                c1 -= corr
                c2 += corr

        dct_block[2, 1] = c1
        dct_block[1, 2] = c2

        # Обратное DCT
        idct_block = idct2(dct_block)
        y_mod[r_start : r_start + 8, c_start : c_start + 8] = idct_block

    watermarked_rgb = ycbcr_to_rgb(y_mod, cb, cr)

    total_embedded = header_total_blocks + payload_total_blocks
    capacity_used_pct = round((total_embedded / total_blocks) * 100, 2)

    return watermarked_rgb, {
        "payload_size_bytes": len(payload),
        "total_blocks_used": total_embedded,
        "max_capacity_bytes": cap["max_payload_bytes"],
        "capacity_used_pct": capacity_used_pct,
        "strength": strength,
        "repetition": repetition,
    }


def extract_dct_raw_bits(image_rgb: np.ndarray) -> np.ndarray:
    """Считывает сырые решения бит из каждого блока 8x8 (0 если D[2,1] >= D[1,2], иначе 1)."""
    y, _, _ = rgb_to_ycbcr(image_rgb)
    n_blocks_y = y.shape[0] // 8
    n_blocks_x = y.shape[1] // 8
    total_blocks = n_blocks_y * n_blocks_x

    bits = np.zeros(total_blocks, dtype=np.uint8)

    for idx in range(total_blocks):
        by = idx // n_blocks_x
        bx = idx % n_blocks_x
        r_start = by * 8
        c_start = bx * 8
        block = y[r_start : r_start + 8, c_start : c_start + 8]
        dct_block = dct2(block)
        if dct_block[2, 1] < dct_block[1, 2]:
            bits[idx] = 1
        else:
            bits[idx] = 0

    return bits


def extract_dct_payload(
    image_rgb: np.ndarray, repetition: int = DEFAULT_PAYLOAD_REPETITION
) -> bytes:
    """Извлекает полезную нагрузку из DCT изображения с мажоритарным голосованием:
    1. Извлекаются сырые биты всех блоков.
    2. Восстанавливается 16-битный заголовок длины по мажоритарному правилу.
    3. Восстанавливаются биты полезной нагрузки по мажоритарному голосованию с учетом чередования.
    """
    raw_bits = extract_dct_raw_bits(image_rgb)
    total_blocks = len(raw_bits)

    header_total_blocks = 16 * HEADER_REPETITION
    if total_blocks < header_total_blocks:
        raise ValueError("Изображение слишком мало для извлечения DCT водяного знака.")

    # 1. Восстанавливаем 16 бит заголовка
    recovered_header_bits = np.zeros(16, dtype=np.uint8)
    for i in range(16):
        votes = [raw_bits[r * 16 + i] for r in range(HEADER_REPETITION)]
        recovered_header_bits[i] = 1 if sum(votes) > (HEADER_REPETITION / 2) else 0

    header_bytes = bits_to_bytes(recovered_header_bits)
    (payload_length,) = struct.unpack(">H", header_bytes)

    # Проверка длины
    max_payload_bits = (total_blocks - header_total_blocks) // repetition
    max_payload_bytes = max_payload_bits // 8

    if payload_length <= 0 or payload_length > max_payload_bytes or payload_length > 10_000:
        raise ValueError(
            f"Водяной знак DCT разрушен или не обнаружен (длина заголовка: {payload_length} байт)."
        )

    # 2. Восстанавливаем биты полезной нагрузки
    n_payload_bits = payload_length * 8
    recovered_payload_bits = np.zeros(n_payload_bits, dtype=np.uint8)
    start_offset = header_total_blocks

    for j in range(n_payload_bits):
        votes = [raw_bits[start_offset + r * n_payload_bits + j] for r in range(repetition)]
        recovered_payload_bits[j] = 1 if sum(votes) > (repetition / 2) else 0

    return bits_to_bytes(recovered_payload_bits)
