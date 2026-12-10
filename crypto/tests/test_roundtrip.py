"""Pytest тесты для проекта WaterMark Lab.

Проверяет:
1. Полный цикл (round trip) встраивания и извлечения LSB с гибридным шифрованием (AES-256-GCM + RSA-2048).
2. Ошибку при использовании неверного закрытого ключа RSA.
3. Обнаружение модификации данных и целостности через тег AES-GCM (tamper detection).
4. Полный цикл DCT с симметричным шифрованием по кодовой фразе.
5. Ошибку при неверной кодовой фразе DCT.
6. Выживаемость водяного знака DCT при сжатии JPEG (качество 75).
7. Разрушение водяного знака LSB при сжатии JPEG.
"""

import io
import pytest
import numpy as np
from PIL import Image

from app.crypto.hybrid import (
    encrypt_lsb_hybrid,
    decrypt_lsb_hybrid,
    encrypt_dct_symmetric,
    decrypt_dct_symmetric,
    generate_rsa_keypair,
)
from app.watermarking.lsb import (
    embed_lsb,
    extract_lsb_payload,
    extract_lsb_raw_bits,
    calculate_ber,
)
from app.watermarking.dct import (
    embed_dct,
    extract_dct_payload,
    DEFAULT_STRENGTH,
    DEFAULT_PAYLOAD_REPETITION,
)
from app.watermarking.metrics import compute_psnr, compute_ssim
from app.watermarking.attacks import apply_attack


@pytest.fixture
def test_image():
    """Создает тестовое RGB изображение 512x512 с градиентом."""
    arr = np.zeros((512, 512, 3), dtype=np.uint8)
    for y in range(512):
        arr[y, :, 0] = y // 2
        arr[y, :, 1] = 128
        arr[y, :, 2] = 255 - (y // 2)
    return arr


def test_lsb_roundtrip(test_image):
    """Тест 1: LSB Round trip с гибридным шифрованием."""
    secret_text = "Секретное сообщение для диплома по криптографии 2026!"
    payload, private_pem = encrypt_lsb_hybrid(secret_text)

    # Внедрение
    watermarked, info = embed_lsb(test_image, payload)
    assert info["capacity_used_pct"] < 5.0

    # Проверка метрик невидимости
    psnr = compute_psnr(test_image, watermarked)
    ssim = compute_ssim(test_image, watermarked)
    assert psnr > 50.0, f"PSNR слишком низкий: {psnr}"
    assert ssim > 0.99, f"SSIM слишком низкий: {ssim}"

    # Извлечение
    extracted_bytes = extract_lsb_payload(watermarked)
    decrypted_text = decrypt_lsb_hybrid(extracted_bytes, private_pem)
    assert decrypted_text == secret_text


def test_lsb_wrong_key(test_image):
    """Тест 2: Ошибка при использовании чужого приватного ключа RSA."""
    secret_text = "Совершенно секретные данные"
    payload, _ = encrypt_lsb_hybrid(secret_text)
    watermarked, _ = embed_lsb(test_image, payload)

    # Генерируем другую пару ключей
    _, wrong_pem = generate_rsa_keypair(2048)

    extracted_bytes = extract_lsb_payload(watermarked)
    with pytest.raises(ValueError, match="Не удалось расшифровать ключ AES|Неверный"):
        decrypt_lsb_hybrid(extracted_bytes, wrong_pem)


def test_lsb_tamper_gcm(test_image):
    """Тест 3: Обнаружение искажения данных благодаря аутентифицированному шифрованию AES-GCM."""
    secret_text = "Целостность должна быть защищена тегом GCM"
    payload, private_pem = encrypt_lsb_hybrid(secret_text)
    watermarked, _ = embed_lsb(test_image, payload)

    # Намеренно искажаем пиксели в области полезной нагрузки (например, инвертируем младшие биты)
    tampered = watermarked.copy()
    flat = tampered.reshape(-1)
    # Искажаем биты именно в области зашифрованного текста (после RSA ключа, nonce и тега)
    # 32 (длина) + (256 + 1 + 12 + 16)*8 = 2312 бит. Искажаем биты ciphertext:
    flat[2350:2400] ^= 1

    extracted_bytes = extract_lsb_payload(tampered)
    with pytest.raises(ValueError, match="целостност|тег|AES-GCM"):
        decrypt_lsb_hybrid(extracted_bytes, private_pem)


def test_dct_roundtrip(test_image):
    """Тест 4: DCT Round trip с деривацией ключа из кодовой фразы."""
    secret_text = "CryptoLab_DCT_2026"
    passphrase = "UltraSecretUniversityPassphrase#123"

    payload = encrypt_dct_symmetric(secret_text, passphrase)
    watermarked, info = embed_dct(test_image, payload, strength=DEFAULT_STRENGTH, repetition=DEFAULT_PAYLOAD_REPETITION)

    # Качество изображения в DCT должно быть достаточно высоким (PSNR > 36 dB)
    psnr = compute_psnr(test_image, watermarked)
    ssim = compute_ssim(test_image, watermarked)
    assert psnr > 36.0, f"PSNR для DCT: {psnr}"
    assert ssim > 0.90, f"SSIM для DCT: {ssim}"

    extracted_bytes = extract_dct_payload(watermarked, repetition=DEFAULT_PAYLOAD_REPETITION)
    decrypted = decrypt_dct_symmetric(extracted_bytes, passphrase)
    assert decrypted == secret_text


def test_dct_wrong_passphrase(test_image):
    """Тест 5: Ошибка при неверной кодовой фразе в режиме DCT."""
    secret_text = "DCT authentication check"
    passphrase = "CorrectPassphrase"
    payload = encrypt_dct_symmetric(secret_text, passphrase)
    watermarked, _ = embed_dct(test_image, payload)

    extracted_bytes = extract_dct_payload(watermarked)
    with pytest.raises(ValueError, match="неверная кодовая фраза|разрушен тег"):
        decrypt_dct_symmetric(extracted_bytes, "WrongPassphrase")


def test_dct_jpeg_survival(test_image):
    """Тест 6: Выживаемость водяного знака DCT при сжатии JPEG с качеством 75."""
    secret_text = "RobustDCT"
    passphrase = "RobustPassphrase2026"

    # Внедряем с достаточной силой (например, 40)
    payload = encrypt_dct_symmetric(secret_text, passphrase)
    watermarked, _ = embed_dct(test_image, payload, strength=42.0, repetition=5)

    # Атака сжатием JPEG Q75
    attacked = apply_attack(watermarked, "jpeg", {"quality": 75})

    # Извлечение из сжатого JPEG
    extracted_bytes = extract_dct_payload(attacked, repetition=5)
    decrypted = decrypt_dct_symmetric(extracted_bytes, passphrase)
    assert decrypted == secret_text, "Водяной знак DCT должен выживать при сжатии JPEG 75!"


def test_lsb_breaking_under_jpeg(test_image):
    """Тест 7: Разрушение водяного знака LSB при сжатии JPEG."""
    secret_text = "FragileLSBMessage"
    payload, private_pem = encrypt_lsb_hybrid(secret_text)
    watermarked, _ = embed_lsb(test_image, payload)

    # Атака JPEG даже с высоким качеством Q85 разрушает младшие биты
    attacked = apply_attack(watermarked, "jpeg", {"quality": 85})

    # Сжатие JPEG квантует высокочастотные компоненты, полностью разрушая LSB
    with pytest.raises(Exception):
        # Либо extract_lsb_payload выбросит ошибку недопустимой длины заголовка,
        # либо decrypt выбросит ошибку тега GCM
        extracted = extract_lsb_payload(attacked)
        decrypt_lsb_hybrid(extracted, private_pem)
