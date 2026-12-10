"""Модуль гибридного шифрования для проекта WaterMark Lab.

Объединяет симметричное шифрование AES-256-GCM и асимметричное RSA-2048 (OAEP),
а также симметричное шифрование с деривацией ключа из пароля (PBKDF2) для DCT.
"""

from __future__ import annotations
import struct
from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.PublicKey import RSA
from Crypto.Protocol.KDF import PBKDF2
from Crypto.Hash import SHA256
from Crypto.Random import get_random_bytes

# Фиксированная соль для PBKDF2 деривации в режиме DCT (для экономии бит в спектральной области)
DCT_KDF_SALT = b"WaterMarkLab_PBKDF2_Salt_2026"
PBKDF2_ITERATIONS = 50_000


def generate_rsa_keypair(bits: int = 2048) -> tuple[RSA.RsaKey, str]:
    """Генерация пары ключей RSA-2048.

    Возвращает объект ключа (содержащий открытый ключ) и строку закрытого ключа в формате PEM.
    """
    key = RSA.generate(bits)
    private_pem = key.export_key(format="PEM").decode("utf-8")
    return key, private_pem


def encrypt_lsb_hybrid(plaintext: str) -> tuple[bytes, str]:
    """Гибридное шифрование для LSB:
    1. Генерируется сессионный 256-битный ключ AES случайным образом.
    2. Сообщение шифруется алгоритмом AES-256 в режиме GCM (аутентифицированное шифрование).
    3. Генерируется пара ключей RSA-2048.
    4. Сессионный ключ AES «заворачивается» (шифруется) открытым ключом RSA с набивкой OAEP (SHA-256).
    5. Формируется бинарный пакет:
       [4 байта: длина полезной нагрузки N]
       [256 байт: RSA-OAEP зашифрованный ключ AES]
       [1 байт: длина nonce (12 байт)]
       [12 байт: nonce AES-GCM]
       [16 байт: тег аутентификации GCM]
       [M байт: зашифрованный текст]

    Возвращает:
        payload: байты для встраивания в LSB
        private_key_pem: строка приватного ключа RSA для скачивания пользователем.
    """
    if not plaintext:
        raise ValueError("Сообщение для сокрытия не может быть пустым.")
    if len(plaintext) > 500:
        raise ValueError("Длина сообщения не должна превышать 500 символов.")

    # 1. Генерируем случайный 256-битный (32 байта) сессионный ключ AES
    aes_key = get_random_bytes(32)

    # 2. Инициализируем AES-GCM с 12-байтным nonce (стандарт NIST SP 800-38D)
    nonce = get_random_bytes(12)
    cipher_aes = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
    data_bytes = plaintext.encode("utf-8")
    ciphertext, tag = cipher_aes.encrypt_and_digest(data_bytes)

    # 3. Генерируем RSA-2048 ключи
    rsa_key, private_pem = generate_rsa_keypair(2048)
    rsa_pub = rsa_key.publickey()

    # 4. Оборачиваем ключ AES с помощью RSA-OAEP (SHA-256)
    cipher_rsa = PKCS1_OAEP.new(rsa_pub, hashAlgo=SHA256)
    wrapped_key = cipher_rsa.encrypt(aes_key)  # Ровно 256 байт для RSA-2048

    # 5. Упаковка полезной нагрузки
    # Формат: wrapped_key (256) + nonce_len (1) + nonce (12) + tag (16) + ciphertext
    inner_payload = wrapped_key + bytes([len(nonce)]) + nonce + tag + ciphertext

    return inner_payload, private_pem


def decrypt_lsb_hybrid(payload_bytes: bytes, private_key_pem: str) -> str:
    """Расшифрование LSB полезной нагрузки:
    1. Проверка и парсинг закрытого ключа RSA.
    2. Извлечение компонентов пакета: wrapped_key, nonce, tag, ciphertext.
    3. Разворачивание ключа AES через RSA-OAEP.
    4. Аутентификация и расшифрование через AES-GCM.
    """
    if not private_key_pem or not private_key_pem.strip():
        raise ValueError("Не передан закрытый ключ RSA для расшифрования.")

    try:
        rsa_priv = RSA.import_key(private_key_pem.strip())
    except Exception as e:
        raise ValueError("Неверный формат RSA приватного ключа PEM.") from e

    # Минимальная длина: 256 (wrapped_key) + 1 (nonce_len) + 12 (nonce) + 16 (tag) = 285 байт
    MIN_LEN = 256 + 1 + 12 + 16
    if len(payload_bytes) < MIN_LEN:
        raise ValueError(
            "Извлеченные данные повреждены или не содержат валидного водяного знака."
        )

    wrapped_key = payload_bytes[:256]
    nonce_len = payload_bytes[256]
    if nonce_len not in (12, 16):
        raise ValueError("Поврежден заголовок водяного знака (неверная длина nonce).")

    offset = 257
    nonce = payload_bytes[offset : offset + nonce_len]
    offset += nonce_len

    tag = payload_bytes[offset : offset + 16]
    offset += 16

    ciphertext = payload_bytes[offset:]

    # 1. RSA-OAEP расшифрование сессионного ключа AES
    cipher_rsa = PKCS1_OAEP.new(rsa_priv, hashAlgo=SHA256)
    try:
        aes_key = cipher_rsa.decrypt(wrapped_key)
    except Exception as e:
        raise ValueError(
            "Не удалось расшифровать ключ AES. Возможно, использован неверный закрытый ключ RSA."
        ) from e

    # 2. AES-GCM аутентифицированное расшифрование
    cipher_aes = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
    try:
        decrypted_bytes = cipher_aes.decrypt_and_verify(ciphertext, tag)
    except ValueError as e:
        raise ValueError(
            "Нарушена целостность данных! Несовпадение тега AES-GCM (знак был искажен или поврежден)."
        ) from e

    try:
        return decrypted_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError("Расшифрованные байты не являются корректным UTF-8 текстом.") from e


def derive_aes_key(passphrase: str) -> bytes:
    """Генерация 256-битного ключа AES из кодовой фразы с помощью PBKDF2-HMAC-SHA256."""
    if not passphrase:
        raise ValueError("Парольная фраза не может быть пустой.")
    return PBKDF2(
        passphrase.encode("utf-8"),
        DCT_KDF_SALT,
        dkLen=32,
        count=PBKDF2_ITERATIONS,
        hmac_hash_module=SHA256,
    )


def encrypt_dct_symmetric(plaintext: str, passphrase: str) -> bytes:
    """Симметричное шифрование AES-256-GCM для режима DCT с деривацией ключа через PBKDF2:
    Пакет:
    [12 байт: nonce]
    [16 байт: тег аутентификации GCM]
    [M байт: зашифрованный текст]
    """
    if not plaintext:
        raise ValueError("Сообщение для сокрытия не может быть пустым.")
    if len(plaintext) > 500:
        raise ValueError("Длина сообщения не должна превышать 500 символов.")
    if not passphrase:
        raise ValueError("Для режима DCT необходима парольная фраза.")

    aes_key = derive_aes_key(passphrase)
    nonce = get_random_bytes(12)
    cipher = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
    ciphertext, tag = cipher.encrypt_and_digest(plaintext.encode("utf-8"))

    # Длина пакета для DCT = 12 + 16 + len(ciphertext)
    return nonce + tag + ciphertext


def decrypt_dct_symmetric(payload_bytes: bytes, passphrase: str) -> str:
    """Расшифрование и проверка целостности пакета DCT по кодовой фразе."""
    if not passphrase:
        raise ValueError("Введите парольную фразу для извлечения DCT знака.")
    if len(payload_bytes) < 28:
        raise ValueError("Длина извлеченных данных недостаточна для структуры AES-GCM.")

    aes_key = derive_aes_key(passphrase)
    nonce = payload_bytes[:12]
    tag = payload_bytes[12:28]
    ciphertext = payload_bytes[28:]

    cipher = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
    try:
        decrypted_bytes = cipher.decrypt_and_verify(ciphertext, tag)
    except ValueError as e:
        raise ValueError(
            "Не удалось расшифровать данные: неверная кодовая фраза или разрушен тег AES-GCM."
        ) from e

    try:
        return decrypted_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError("Расшифрованный текст поврежден.") from e
