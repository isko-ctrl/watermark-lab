"""Модуль моделирования атак на стеганографические водяные знаки.

Включает атаки:
1. Сжатие JPEG с заданным качеством (1-100)
2. Аддитивный гауссов шум с заданным среднеквадратичным отклонением (сигма)
3. Гауссово размытие (blur)
4. Масштабирование (уменьшение с последующим восстановлением размера)

КЛЮЧЕВАЯ ЛОГИКА:
- Для честного сравнения LSB vs DCT мы внедряем одно и то же сообщение
  обоими методами, атакуем КАЖДОЕ из двух изображений независимо, и
  вычисляем BER сравнивая битовый поток ДО и ПОСЛЕ атаки.
- BER для метода X вычисляется только если изображение несёт водяной знак X.
- «Живучесть» = успешная расшифровка (функциональный тест), а не только BER.
"""

from __future__ import annotations
import io
import numpy as np
from PIL import Image, ImageFilter
from app.watermarking.lsb import extract_lsb_raw_bits, calculate_ber, extract_lsb_payload
from app.watermarking.dct import (
    extract_dct_raw_bits,
    extract_dct_payload,
    embed_dct,
    DEFAULT_STRENGTH,
    DEFAULT_PAYLOAD_REPETITION,
)
from app.watermarking.lsb import embed_lsb


def apply_attack(
    image_rgb: np.ndarray,
    attack_type: str,
    params: dict,
) -> np.ndarray:
    """Применяет выбранную атаку к RGB изображению (uint8).

    Возвращает атакованное изображение того же размера (uint8 RGB).
    """
    pil_img = Image.fromarray(image_rgb, mode="RGB")
    attack = attack_type.lower()

    if attack == "jpeg":
        # JPEG разрушает младшие биты за счёт квантования DCT-коэффициентов.
        # При Q<85 LSB полностью уничтожается; DCT с повторениями выживает до Q≥75.
        quality = int(params.get("quality", 75))
        quality = max(1, min(100, quality))
        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=quality)
        buf.seek(0)
        attacked_pil = Image.open(buf).convert("RGB")
        return np.array(attacked_pil, dtype=np.uint8)

    elif attack == "noise":
        sigma = float(params.get("sigma", 10.0))
        sigma = max(0.0, min(100.0, sigma))
        if sigma == 0.0:
            return image_rgb.copy()
        # Гауссов шум изменяет каждый пиксель случайно → LSB разрушается почти мгновенно
        noise = np.random.normal(0, sigma, image_rgb.shape)
        noisy = np.clip(image_rgb.astype(np.float64) + noise, 0, 255).astype(np.uint8)
        return noisy

    elif attack == "blur":
        radius = float(params.get("radius", 1.0))
        radius = max(0.1, min(10.0, radius))
        # Размытие усредняет соседние пиксели → младшие биты (LSB) разрушаются полностью
        attacked_pil = pil_img.filter(ImageFilter.GaussianBlur(radius=radius))
        return np.array(attacked_pil, dtype=np.uint8)

    elif attack == "resize":
        percent = float(params.get("percent", 75.0))
        percent = max(20.0, min(99.0, percent))
        orig_w, orig_h = pil_img.size
        new_w = max(8, int(orig_w * percent / 100.0))
        new_h = max(8, int(orig_h * percent / 100.0))
        # Уменьшение + интерполяция обратно разрушает высокочастотные детали
        downscaled = pil_img.resize((new_w, new_h), Image.Resampling.BILINEAR)
        upscaled = downscaled.resize((orig_w, orig_h), Image.Resampling.BILINEAR)
        return np.array(upscaled, dtype=np.uint8)

    elif attack == "crop":
        # Обрезка краев на заданный процент (половина с каждой стороны) и возврат к исходному размеру
        percent = float(params.get("percent", 10.0))
        percent = max(1.0, min(50.0, percent))
        orig_w, orig_h = pil_img.size
        dx = max(1, int(orig_w * (percent / 200.0)))
        dy = max(1, int(orig_h * (percent / 200.0)))
        cropped = pil_img.crop((dx, dy, max(dx + 8, orig_w - dx), max(dy + 8, orig_h - dy)))
        restored = cropped.resize((orig_w, orig_h), Image.Resampling.BILINEAR)
        return np.array(restored, dtype=np.uint8)

    elif attack == "rotate":
        # Поворот на заданный угол (градусы) вокруг центра с сохранением размеров кадра
        angle = float(params.get("angle", 2.0))
        angle = max(-45.0, min(45.0, angle))
        rotated = pil_img.rotate(angle, resample=Image.Resampling.BILINEAR, expand=False)
        return np.array(rotated, dtype=np.uint8)

    else:
        raise ValueError(f"Неизвестный тип атаки: {attack_type}")


def compute_ber_for_method(
    original_bits: list[int],
    attacked_arr: np.ndarray,
    method: str,
) -> float:
    """Вычисляет BER для одного метода на основе РЕАЛЬНО внедрённых битов.

    Args:
        original_bits: биты, извлечённые из ИСХОДНОГО водяного изображения ДО атаки
        attacked_arr:  атакованное изображение
        method:        "lsb" или "dct"

    Returns:
        BER в диапазоне [0.0, 1.0].  0.5 = полностью случайный шум (знак разрушен).
    """
    orig_arr = np.array(original_bits, dtype=np.uint8)
    n = len(orig_arr)
    if n == 0:
        return 0.5  # нет данных → нельзя оценить

    if method == "lsb":
        extracted = extract_lsb_raw_bits(attacked_arr)
    else:
        extracted = extract_dct_raw_bits(attacked_arr)

    # Сравниваем только те биты, которые у нас есть
    min_len = min(n, len(extracted))
    if min_len == 0:
        return 0.5
    return float(calculate_ber(orig_arr[:min_len], extracted[:min_len]))


def evaluate_dual_attack(
    cover_arr: np.ndarray,
    attack_type: str,
    attack_params: dict,
    lsb_payload: bytes,
    dct_payload: bytes,
    dct_strength: float = DEFAULT_STRENGTH,
    dct_repetition: int = DEFAULT_PAYLOAD_REPETITION,
    private_key_pem: str = "",
    passphrase: str = "",
) -> dict:
    """Встраивает водяной знак обоими методами, атакует, вычисляет BER для каждого.

    Это главная точка входа для вкладки Attack:
    1. Встраивает lsb_payload в cover → lsb_watermarked
    2. Встраивает dct_payload в cover → dct_watermarked
    3. Применяет атаку к каждому
    4. Извлекает биты из атакованных изображений и считает BER
    5. Пробует функционально расшифровать (живучесть)

    Returns dict с ключами:
        lsb_watermarked, dct_watermarked,
        lsb_attacked, dct_attacked,
        lsb_ber, dct_ber,
        lsb_alive, dct_alive,
        lsb_recovered, dct_recovered
    """
    result: dict = {
        "lsb_watermarked": None,
        "dct_watermarked": None,
        "lsb_attacked": None,
        "dct_attacked": None,
        "lsb_ber": None,
        "dct_ber": None,
        "lsb_alive": False,
        "dct_alive": False,
        "lsb_recovered": None,
        "dct_recovered": None,
    }

    # --- LSB ---
    try:
        lsb_wm, _ = embed_lsb(cover_arr, lsb_payload)
        result["lsb_watermarked"] = lsb_wm
        # Снимаем «эталонные» биты ДО атаки
        lsb_ref_bits = extract_lsb_raw_bits(lsb_wm)

        lsb_attacked = apply_attack(lsb_wm, attack_type, attack_params)
        result["lsb_attacked"] = lsb_attacked

        # BER: сравниваем биты в атакованном изображении с эталоном
        result["lsb_ber"] = compute_ber_for_method(lsb_ref_bits.tolist(), lsb_attacked, "lsb")

        # Функциональный тест: пытаемся полностью расшифровать
        try:
            extracted_payload = extract_lsb_payload(lsb_attacked)
            if private_key_pem:
                from app.crypto.hybrid import decrypt_lsb_hybrid
                msg = decrypt_lsb_hybrid(extracted_payload, private_key_pem)
                result["lsb_alive"] = True
                result["lsb_recovered"] = msg
        except Exception:
            result["lsb_alive"] = False

    except Exception as e:
        result["lsb_ber"] = 0.5
        result["lsb_alive"] = False

    # --- DCT ---
    try:
        dct_wm, _ = embed_dct(
            cover_arr,
            dct_payload,
            strength=dct_strength,
            repetition=dct_repetition,
        )
        result["dct_watermarked"] = dct_wm
        # Снимаем «эталонные» биты ДО атаки
        dct_ref_bits = extract_dct_raw_bits(dct_wm)

        dct_attacked = apply_attack(dct_wm, attack_type, attack_params)
        result["dct_attacked"] = dct_attacked

        # BER: сравниваем биты в атакованном изображении с эталоном
        result["dct_ber"] = compute_ber_for_method(dct_ref_bits.tolist(), dct_attacked, "dct")

        # Функциональный тест: пытаемся полностью расшифровать
        try:
            extracted_payload = extract_dct_payload(dct_attacked, repetition=dct_repetition)
            if passphrase:
                from app.crypto.hybrid import decrypt_dct_symmetric
                msg = decrypt_dct_symmetric(extracted_payload, passphrase)
                result["dct_alive"] = True
                result["dct_recovered"] = msg
        except Exception:
            result["dct_alive"] = False

    except Exception as e:
        result["dct_ber"] = 0.5
        result["dct_alive"] = False

    return result


# ---------------------------------------------------------------------------
# Старый API (используется только в тестах test_roundtrip.py напрямую)
# ---------------------------------------------------------------------------

def evaluate_attacks_survival(
    attacked_arr: np.ndarray,
    method: str,
    original_lsb_bits: list[int] | None = None,
    original_dct_bits: list[int] | None = None,
    passphrase: str = "",
    private_key_pem: str = "",
) -> dict:
    """(Устаревший API) Оценивает BER и живучесть после атаки.

    Вычисляет BER только если переданы оригинальные биты (original_*_bits).
    Если биты не переданы — BER не вычисляется (None), не подставляются мок-значения.

    Для функциональной проверки живучести DCT требуется passphrase,
    для LSB — private_key_pem. Без ключей считаем знак разрушенным.
    """
    result = {
        "lsb_ber": None,
        "dct_ber": None,
        "lsb_alive": False,
        "dct_alive": False,
        "status_text": "",
        "recovered_message": None,
    }

    # BER для LSB — только если есть эталонные биты
    if original_lsb_bits is not None and len(original_lsb_bits) > 0:
        result["lsb_ber"] = compute_ber_for_method(original_lsb_bits, attacked_arr, "lsb")

    # BER для DCT — только если есть эталонные биты
    if original_dct_bits is not None and len(original_dct_bits) > 0:
        result["dct_ber"] = compute_ber_for_method(original_dct_bits, attacked_arr, "dct")

    # Функциональный тест LSB — требует ключа
    if private_key_pem and private_key_pem.strip():
        try:
            from app.crypto.hybrid import decrypt_lsb_hybrid
            lsb_bytes = extract_lsb_payload(attacked_arr)
            msg = decrypt_lsb_hybrid(lsb_bytes, private_key_pem)
            result["lsb_alive"] = True
            if method == "lsb":
                result["recovered_message"] = msg
        except Exception:
            result["lsb_alive"] = False

    # Функциональный тест DCT — требует пароля
    if passphrase and passphrase.strip():
        try:
            from app.crypto.hybrid import decrypt_dct_symmetric
            dct_bytes = extract_dct_payload(attacked_arr)
            msg = decrypt_dct_symmetric(dct_bytes, passphrase)
            result["dct_alive"] = True
            if method == "dct":
                result["recovered_message"] = msg
        except Exception:
            result["dct_alive"] = False

    active_alive = result["dct_alive"] if method == "dct" else result["lsb_alive"]
    result["status_text"] = "знак жив" if active_alive else "знак разрушен"

    return result


# ---------------------------------------------------------------------------
# ЧЕСТНАЯ ПРОВЕРКА ДЛЯ ВКЛАДКИ «АТАКИ»
# ---------------------------------------------------------------------------

DEFAULT_TEST_MESSAGE = "WaterMark Lab: тест устойчивости"


def _ber(ref: np.ndarray, got: np.ndarray) -> float:
    """Доля несовпавших бит. 0.5 = знак полностью разрушен."""
    n = min(len(ref), len(got))
    if n == 0:
        return 0.5
    return float(np.mean(np.asarray(ref[:n]) != np.asarray(got[:n])))


def evaluate_image_attack(
    base_arr: np.ndarray,
    attack_type: str,
    attack_params: dict,
    method: str = "lsb",
    private_key_pem: str = "",
    passphrase: str = "",
    dct_strength: float = DEFAULT_STRENGTH,
) -> dict:
    """Сравнивает LSB и DCT на одной и той же картинке и одном и том же сообщении.

    Для КАЖДОГО метода отдельно:
      1. внедряем знак именно этим методом;
      2. запоминаем биты ДО атаки (только те, что реально несут данные);
      3. атакуем эту картинку;
      4. считаем BER по тем же битам и пробуем расшифровать.
    Поэтому BER метода X никогда не считается на картинке без знака X.
    """
    from app.crypto.hybrid import (
        encrypt_lsb_hybrid,
        decrypt_lsb_hybrid,
        encrypt_dct_symmetric,
        decrypt_dct_symmetric,
    )
    from app.watermarking.dct import get_dct_capacity

    # 1. Какое сообщение использовать для теста
    message = DEFAULT_TEST_MESSAGE
    try:
        if method == "lsb" and private_key_pem and private_key_pem.strip():
            message = decrypt_lsb_hybrid(extract_lsb_payload(base_arr), private_key_pem)
        elif method == "dct" and passphrase:
            message = decrypt_dct_symmetric(extract_dct_payload(base_arr), passphrase)
    except Exception:
        pass  # ключей нет или знак не читается: берём тестовое сообщение

    h, w = base_arr.shape[:2]
    limit = max(1, get_dct_capacity(h, w)["max_message_chars"])
    message = message.encode("utf-8")[:limit].decode("utf-8", errors="ignore") or "test"
    test_pass = passphrase or "wmlab-test"

    result = {
        "lsb_ber": 0.5, "dct_ber": 0.5,
        "lsb_alive": False, "dct_alive": False,
        "lsb_recovered": None, "dct_recovered": None,
        "message_used": message,
    }

    # 2. LSB
    try:
        lsb_payload, lsb_pem = encrypt_lsb_hybrid(message)
        lsb_wm, _ = embed_lsb(base_arr, lsb_payload)
        n_used = (4 + len(lsb_payload)) * 8
        ref = np.asarray(extract_lsb_raw_bits(lsb_wm))[:n_used]
        attacked = apply_attack(lsb_wm, attack_type, attack_params)
        got = np.asarray(extract_lsb_raw_bits(attacked))[:n_used]
        result["lsb_ber"] = _ber(ref, got)
        try:
            rec = decrypt_lsb_hybrid(extract_lsb_payload(attacked), lsb_pem)
            result["lsb_alive"] = (rec == message)
            result["lsb_recovered"] = rec
        except Exception:
            pass
    except Exception:
        pass

    # 3. DCT
    try:
        dct_payload = encrypt_dct_symmetric(message, test_pass)
        dct_wm, info = embed_dct(
            base_arr, dct_payload,
            strength=dct_strength, repetition=DEFAULT_PAYLOAD_REPETITION,
        )
        n_blocks = int(info["total_blocks_used"])
        ref = np.asarray(extract_dct_raw_bits(dct_wm))[:n_blocks]
        attacked = apply_attack(dct_wm, attack_type, attack_params)
        got = np.asarray(extract_dct_raw_bits(attacked))[:n_blocks]
        result["dct_ber"] = _ber(ref, got)
        try:
            rec = decrypt_dct_symmetric(
                extract_dct_payload(attacked, repetition=DEFAULT_PAYLOAD_REPETITION), test_pass
            )
            result["dct_alive"] = (rec == message)
            result["dct_recovered"] = rec
        except Exception:
            pass
    except Exception:
        pass

    return result


# ---------------------------------------------------------------------------
# НАБОР АТАК (PHASE 1A) И АНАЛИЗ СИЛЫ DCT (PHASE 1B)
# ---------------------------------------------------------------------------

ATTACK_SUITE_SPEC = [
    {"id": "jpeg_90", "label": "JPEG Q=90", "attack_type": "jpeg", "params": {"quality": 90}},
    {"id": "jpeg_75", "label": "JPEG Q=75", "attack_type": "jpeg", "params": {"quality": 75}},
    {"id": "jpeg_50", "label": "JPEG Q=50", "attack_type": "jpeg", "params": {"quality": 50}},
    {"id": "noise_5", "label": "Шум σ=5", "attack_type": "noise", "params": {"sigma": 5}},
    {"id": "noise_15", "label": "Шум σ=15", "attack_type": "noise", "params": {"sigma": 15}},
    {"id": "blur_1", "label": "Размытие r=1", "attack_type": "blur", "params": {"radius": 1.0}},
    {"id": "blur_2", "label": "Размытие r=2", "attack_type": "blur", "params": {"radius": 2.0}},
    {"id": "resize_75", "label": "Масштаб 75%", "attack_type": "resize", "params": {"percent": 75}},
    {"id": "resize_50", "label": "Масштаб 50%", "attack_type": "resize", "params": {"percent": 50}},
    {"id": "crop_10", "label": "Обрезка 10%", "attack_type": "crop", "params": {"percent": 10}},
    {"id": "rotate_2", "label": "Поворот 2°", "attack_type": "rotate", "params": {"angle": 2.0}},
]


def _fit_message_to_dct_capacity(image_rgb: np.ndarray, message: str) -> str:
    """Подрезает сообщение под ёмкость DCT блоков, чтобы сравнение обоих методов было корректным."""
    from app.watermarking.dct import get_dct_capacity

    h, w = image_rgb.shape[:2]
    limit = max(1, get_dct_capacity(h, w)["max_message_chars"])
    msg = (message or DEFAULT_TEST_MESSAGE).strip() or DEFAULT_TEST_MESSAGE
    # Обрезаем по UTF-8 байтам, так как payload шифруется в UTF-8
    encoded = msg.encode("utf-8")[:limit]
    fitted = encoded.decode("utf-8", errors="ignore").strip()
    return fitted or "test"


def run_attack_suite(
    base_arr: np.ndarray,
    message: str = DEFAULT_TEST_MESSAGE,
    passphrase: str = "wmlab-test",
    dct_strength: float = DEFAULT_STRENGTH,
) -> dict:
    """Запускает серию из 11 атак на одном и том же изображении и сообщении для LSB и DCT.

    Для честности и скорости шифрование и встраивание выполняются один раз для каждого метода,
    затем обе стего-картинки подвергаются одинаковому набору атак.
    """
    from app.crypto.hybrid import (
        encrypt_lsb_hybrid,
        decrypt_lsb_hybrid,
        encrypt_dct_symmetric,
        decrypt_dct_symmetric,
    )

    msg = _fit_message_to_dct_capacity(base_arr, message)
    phrase = (passphrase or "").strip() or "wmlab-test"

    # 1. Однократное встраивание LSB и фиксация эталонных бит
    lsb_payload, lsb_pem = encrypt_lsb_hybrid(msg)
    lsb_wm, _ = embed_lsb(base_arr, lsb_payload)
    lsb_n_bits = (4 + len(lsb_payload)) * 8
    lsb_ref_bits = np.asarray(extract_lsb_raw_bits(lsb_wm))[:lsb_n_bits]

    # 2. Однократное встраивание DCT и фиксация эталонных бит
    dct_payload = encrypt_dct_symmetric(msg, phrase)
    dct_wm, dct_info = embed_dct(
        base_arr,
        dct_payload,
        strength=dct_strength,
        repetition=DEFAULT_PAYLOAD_REPETITION,
    )
    dct_n_blocks = int(dct_info["total_blocks_used"])
    dct_ref_bits = np.asarray(extract_dct_raw_bits(dct_wm))[:dct_n_blocks]

    results = []
    for spec in ATTACK_SUITE_SPEC:
        atype = spec["attack_type"]
        aparams = spec["params"]

        # Атака на LSB
        lsb_att = apply_attack(lsb_wm, atype, aparams)
        lsb_got = np.asarray(extract_lsb_raw_bits(lsb_att))[:lsb_n_bits]
        lsb_ber = round(_ber(lsb_ref_bits, lsb_got), 4)
        lsb_alive = False
        try:
            rec_lsb = decrypt_lsb_hybrid(extract_lsb_payload(lsb_att), lsb_pem)
            lsb_alive = (rec_lsb == msg)
        except Exception:
            lsb_alive = False

        # Атака на DCT
        dct_att = apply_attack(dct_wm, atype, aparams)
        dct_got = np.asarray(extract_dct_raw_bits(dct_att))[:dct_n_blocks]
        dct_ber = round(_ber(dct_ref_bits, dct_got), 4)
        dct_alive = False
        try:
            rec_dct = decrypt_dct_symmetric(
                extract_dct_payload(dct_att, repetition=DEFAULT_PAYLOAD_REPETITION),
                phrase,
            )
            dct_alive = (rec_dct == msg)
        except Exception:
            dct_alive = False

        results.append({
            "id": spec["id"],
            "label": spec["label"],
            "attack_type": atype,
            "params": aparams,
            "lsb_ber": lsb_ber,
            "dct_ber": dct_ber,
            "lsb_alive": lsb_alive,
            "dct_alive": dct_alive,
        })

    return {
        "message_used": msg,
        "strength": dct_strength,
        "results": results,
    }


def run_strength_sweep(
    base_arr: np.ndarray,
    message: str = DEFAULT_TEST_MESSAGE,
    passphrase: str = "wmlab-test",
    strengths: list[float] | None = None,
    jpeg_quality: int = 75,
) -> dict:
    """Исследует компромисс между незаметностью (PSNR) и стойкостью (BER при JPEG Q=75)
    для метода DCT при разных значениях силы возмущения Δ.
    """
    from app.crypto.hybrid import encrypt_dct_symmetric, decrypt_dct_symmetric
    from app.watermarking.metrics import compute_psnr

    if not strengths:
        strengths = [15.0, 25.0, 35.0, 50.0, 70.0]

    msg = _fit_message_to_dct_capacity(base_arr, message)
    phrase = (passphrase or "").strip() or "wmlab-test"
    dct_payload = encrypt_dct_symmetric(msg, phrase)

    points = []
    for s in strengths:
        s_val = float(s)
        dct_wm, info = embed_dct(
            base_arr,
            dct_payload,
            strength=s_val,
            repetition=DEFAULT_PAYLOAD_REPETITION,
        )
        psnr = compute_psnr(base_arr, dct_wm)

        n_blocks = int(info["total_blocks_used"])
        ref_bits = np.asarray(extract_dct_raw_bits(dct_wm))[:n_blocks]

        attacked = apply_attack(dct_wm, "jpeg", {"quality": jpeg_quality})
        got_bits = np.asarray(extract_dct_raw_bits(attacked))[:n_blocks]
        ber = round(_ber(ref_bits, got_bits), 4)

        alive = False
        try:
            rec = decrypt_dct_symmetric(
                extract_dct_payload(attacked, repetition=DEFAULT_PAYLOAD_REPETITION),
                phrase,
            )
            alive = (rec == msg)
        except Exception:
            alive = False

        points.append({
            "strength": s_val,
            "psnr": psnr,
            "ber": ber,
            "alive": alive,
        })

    # Формулируем краткий вывод в одно предложение на основе реальных замеров
    zero_ber_points = [p for p in points if p["alive"] and p["ber"] == 0.0]
    surviving = [p for p in points if p["alive"]]
    if zero_ber_points:
        optimal = zero_ber_points[0]
        conclusion = (
            f"Оптимальный компромисс — при Δ = {int(optimal['strength'])}: "
            f"PSNR = {optimal['psnr']:.1f} дБ при нулевой ошибке BER = 0.0% после JPEG Q={jpeg_quality}."
        )
    elif surviving:
        optimal = surviving[0]
        conclusion = (
            f"Начиная с Δ = {int(optimal['strength'])} знак выживает после JPEG Q={jpeg_quality} "
            f"(PSNR = {optimal['psnr']:.1f} дБ, BER = {optimal['ber'] * 100:.2f}%)."
        )
    else:
        best = min(points, key=lambda p: p["ber"])
        conclusion = (
            f"Рост Δ снижает BER с {points[0]['ber'] * 100:.1f}% до {best['ber'] * 100:.1f}%, "
            f"но уменьшает PSNR с {points[0]['psnr']:.1f} до {best['psnr']:.1f} дБ."
        )

    return {
        "message_used": msg,
        "jpeg_quality": jpeg_quality,
        "points": points,
        "conclusion": conclusion,
    }
