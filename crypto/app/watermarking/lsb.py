"""Модуль стеганографии методом LSB (наименее значащий бит).

Внедряет биты зашифрованной полезной нагрузки в младшие биты каналов RGB.
Предоставляет функции встраивания, извлечения и расчета битовой ошибки (BER).
"""

from __future__ import annotations
import struct
import numpy as np


def bytes_to_bits(data: bytes) -> np.ndarray:
    """Преобразует массив байт в одномерный массив бит (uint8) порядка MSB -> LSB."""
    unpacked = np.unpackbits(np.frombuffer(data, dtype=np.uint8))
    return unpacked


def bits_to_bytes(bits: np.ndarray) -> bytes:
    """Преобразует массив бит (кратный 8) обратно в байты."""
    # Обрезаем до кратности 8
    n_bytes = len(bits) // 8
    bits_trimmed = bits[: n_bytes * 8]
    packed = np.packbits(bits_trimmed)
    return packed.tobytes()


def embed_lsb(cover_rgb: np.ndarray, payload: bytes) -> tuple[np.ndarray, dict]:
    """Внедрение полезной нагрузки в LSB пикселей RGB изображения.

    Формат внедрения:
    - 4 байта (32 бита): длина полезной нагрузки (unsigned int big-endian)
    - N байт полезной нагрузки

    Возвращает:
        watermarked_rgb: модифицированный массив изображения (H, W, 3)
        info: словарь с размером нагрузки, емкостью и процентом использования.
    """
    height, width, channels = cover_rgb.shape
    total_capacity_bits = height * width * channels
    total_capacity_bytes = total_capacity_bits // 8

    # Полный поток: 4 байта длины + payload
    length_prefix = struct.pack(">I", len(payload))
    stream = length_prefix + payload
    stream_bits = bytes_to_bits(stream)

    if len(stream_bits) > total_capacity_bits:
        raise ValueError(
            f"Размер данных ({len(stream)} байт) превышает емкость изображения ({total_capacity_bytes} байт)."
        )

    # Копируем массив и модифицируем младший бит
    watermarked = cover_rgb.copy()
    flat = watermarked.reshape(-1)
    n_bits = len(stream_bits)

    # Очищаем младший бит (AND 0xFE / 254) и устанавливаем бит сообщения (OR bit)
    flat[:n_bits] = (flat[:n_bits] & 0xFE) | stream_bits

    capacity_used_pct = round((len(stream_bits) / total_capacity_bits) * 100, 2)

    return watermarked, {
        "payload_size_bytes": len(payload),
        "total_bits_embedded": n_bits,
        "max_capacity_bytes": total_capacity_bytes,
        "capacity_used_pct": capacity_used_pct,
    }


def extract_lsb_raw_bits(image_rgb: np.ndarray) -> np.ndarray:
    """Извлекает массив всех младших бит из RGB каналов."""
    flat = image_rgb.reshape(-1)
    return (flat & 1).astype(np.uint8)


def extract_lsb_payload(image_rgb: np.ndarray) -> bytes:
    """Извлекает байты полезной нагрузки из LSB изображения."""
    flat = image_rgb.reshape(-1)
    total_bits = len(flat)

    if total_bits < 32:
        raise ValueError("Изображение слишком мало для считывания заголовка водяного знака.")

    # 1. Считываем первые 32 бита (длина полезной нагрузки в байтах)
    header_bits = (flat[:32] & 1).astype(np.uint8)
    header_bytes = bits_to_bytes(header_bits)
    (payload_length,) = struct.unpack(">I", header_bytes)

    # Проверка адекватности длины
    max_possible_bytes = (total_bits - 32) // 8
    if payload_length <= 0 or payload_length > max_possible_bytes or payload_length > 100_000:
        raise ValueError(
            f"Водяной знак LSB поврежден или отсутствует (недопустимая длина: {payload_length} байт)."
        )

    # 2. Считываем биты полезной нагрузки
    payload_bits_count = payload_length * 8
    payload_raw_bits = (flat[32 : 32 + payload_bits_count] & 1).astype(np.uint8)
    payload_bytes = bits_to_bytes(payload_raw_bits)

    return payload_bytes


def calculate_ber(original_bits: np.ndarray, extracted_bits: np.ndarray) -> float:
    """Вычисляет коэффициент битовых ошибок (Bit Error Rate).

    BER = (количество ошибочных бит) / (общее число бит).
    Значение в диапазоне [0.0, 1.0].
    """
    length = min(len(original_bits), len(extracted_bits))
    if length == 0:
        return 1.0
    errors = np.count_nonzero(original_bits[:length] != extracted_bits[:length])
    return round(float(errors / length), 4)
