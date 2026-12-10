"""WaterMark Lab - Главный модуль FastAPI.

Обеспечивает REST API для гибридного шифрования, встраивания LSB/DCT водяных знаков,
моделирования атак и сравнительного анализа блочных режимов AES (ECB, CBC, CTR).
"""

from __future__ import annotations
import os
import io
import re
import base64
from pathlib import Path
import numpy as np
from PIL import Image

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.crypto.hybrid import (
    encrypt_lsb_hybrid,
    decrypt_lsb_hybrid,
    encrypt_dct_symmetric,
    decrypt_dct_symmetric,
)
from app.crypto.image_cipher import (
    encrypt_image_mode,
    shannon_entropy,
    adjacent_pixel_correlation,
    compute_histogram_bins,
)
from app.watermarking.lsb import (
    embed_lsb,
    extract_lsb_payload,
    extract_lsb_raw_bits,
)
from app.watermarking.dct import (
    embed_dct,
    extract_dct_payload,
    extract_dct_raw_bits,
    get_dct_capacity,
    DEFAULT_STRENGTH,
    DEFAULT_PAYLOAD_REPETITION,
)
from app.watermarking.metrics import compute_all_metrics
from app.watermarking.attacks import (
    apply_attack,
    evaluate_attacks_survival,
    evaluate_image_attack,
    run_attack_suite,
    run_strength_sweep,
    DEFAULT_TEST_MESSAGE,
)
from app.watermarking.steganalysis import analyze_steganalysis
from app.watermarking.visible import apply_visible_watermark

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
SAMPLES_DIR = BASE_DIR / "samples"
MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_DIM = 1024
MAX_MESSAGE_LEN = 500

app = FastAPI(
    title="WaterMark Lab",
    description="Интерактивная лаборатория гибридного шифрования и цифровых водяных знаков",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def load_pil_from_base64_or_bytes(data_str_or_bytes: str | bytes) -> Image.Image:
    """Загружает и валидирует реальное изображение из base64 data URL или сырых байт."""
    if isinstance(data_str_or_bytes, str):
        if "," in data_str_or_bytes:
            # Отсекаем префикс data:image/...;base64,
            _, b64_data = data_str_or_bytes.split(",", 1)
        else:
            b64_data = data_str_or_bytes
        try:
            raw_bytes = base64.b64decode(b64_data)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Некорректная кодировка base64 изображения.",
            ) from e
    else:
        raw_bytes = data_str_or_bytes

    if len(raw_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Размер файла превышает лимит 5 МБ.",
        )

    try:
        pil_img = Image.open(io.BytesIO(raw_bytes))
        pil_img.verify()
        # Повторно открываем после verify() для дальнейшей работы
        pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Файл не является допустимым изображением (PNG/JPEG/WEBP).",
        ) from e

    # Уменьшение до 1024 px по длинной стороне при необходимости
    w, h = pil_img.size
    if max(w, h) > MAX_IMAGE_DIM:
        scale = MAX_IMAGE_DIM / max(w, h)
        new_w = max(16, int(w * scale))
        new_h = max(16, int(h * scale))
        pil_img = pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        w, h = pil_img.size

    # Для удобства DCT блоки 8x8: обрезаем до кратности 8
    pad_w = w - (w % 8)
    pad_h = h - (h % 8)
    if pad_w != w or pad_h != h:
        pil_img = pil_img.crop((0, 0, pad_w, pad_h))

    return pil_img


def pil_to_base64_png(pil_img: Image.Image) -> str:
    """Конвертирует PIL изображение в base64 PNG data URL."""
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{b64}"


def array_to_base64_png(arr: np.ndarray) -> str:
    """Конвертирует numpy RGB массив в base64 PNG data URL."""
    pil_img = Image.fromarray(arr, mode="RGB")
    return pil_to_base64_png(pil_img)


# -------------------------------------------------------------
# Pydantic Модели запросов
# -------------------------------------------------------------
class EmbedRequest(BaseModel):
    image_data: str = Field(..., description="Base64 Data URL изображения или имя сэмпла (sample:cover)")
    message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LEN)
    method: str = Field("lsb", pattern="^(lsb|dct)$")
    strength: float = Field(DEFAULT_STRENGTH, ge=5.0, le=100.0)
    passphrase: str = Field("", description="Пароль для DCT деривации AES ключа")


class ExtractRequest(BaseModel):
    image_data: str = Field(..., description="Base64 Data URL изображения с водяным знаком")
    method: str = Field("lsb", pattern="^(lsb|dct)$")
    private_key_pem: str = Field("", description="RSA Private Key PEM для LSB")
    passphrase: str = Field("", description="Парольная фраза для DCT")


ATTACK_ALIASES = {
    "scale": "resize", "scaling": "resize", "downscale": "resize",
    "gauss": "noise", "gaussian": "noise", "gaussian_noise": "noise",
    "jpg": "jpeg", "blurring": "blur",
}


class AttackRequest(BaseModel):
    """Мягкая схема: лишние поля игнорируются, null вместо строки не ломает запрос."""
    image_data: str = Field(..., description="Base64 Data URL тестируемого изображения")
    attack_type: str = Field(...)
    params: dict | None = None
    method: str | None = "lsb"
    original_lsb_bits: list[int] | None = None  # больше не используется
    original_dct_bits: list[int] | None = None  # больше не используется
    passphrase: str | None = ""
    private_key_pem: str | None = ""


class EncryptImageRequest(BaseModel):
    image_data: str = Field(..., description="Base64 Data URL изображения или имя сэмпла")
    mode: str = Field("ecb", pattern="^(ecb|cbc|ctr)$")


class AttackSuiteRequest(BaseModel):
    image_data: str = Field("sample:cover", description="Base64 Data URL изображения или sample:cover")
    message: str = Field(DEFAULT_TEST_MESSAGE, min_length=1, max_length=MAX_MESSAGE_LEN)
    passphrase: str | None = "wmlab-test"
    strength: float = Field(DEFAULT_STRENGTH, ge=5.0, le=100.0)


class StrengthSweepRequest(BaseModel):
    image_data: str = Field("sample:cover", description="Base64 Data URL изображения или sample:cover")
    message: str = Field(DEFAULT_TEST_MESSAGE, min_length=1, max_length=MAX_MESSAGE_LEN)
    passphrase: str | None = "wmlab-test"
    strengths: list[float] | None = None
    jpeg_quality: int = Field(75, ge=10, le=100)


class SteganalysisRequest(BaseModel):
    cover_image: str = Field("sample:cover", description="Исходное изображение (или sample:cover)")
    watermarked_image: str | None = None
    target_mode: str = Field("lsb", pattern="^(lsb|dct|uploaded)$")
    message: str = Field("Steganalysis Test 2026", min_length=1, max_length=MAX_MESSAGE_LEN)
    passphrase: str | None = "wmlab-test"


class VisibleEmbedRequest(BaseModel):
    image_data: str = Field("sample:cover")
    watermark_type: str = Field("text", pattern="^(text|logo)$")
    text: str = Field("© WaterMark Lab 2026", max_length=120)
    logo_data: str | None = None
    position: str = Field("bottom-right", pattern="^(top-left|top-right|bottom-left|bottom-right|center|tile)$")
    opacity: float = Field(0.45, ge=0.05, le=1.0)
    combo_invisible: str = Field("none", pattern="^(none|lsb|dct)$")
    secret_message: str | None = ""
    passphrase: str | None = ""
    strength: float = Field(DEFAULT_STRENGTH, ge=5.0, le=100.0)


def load_rgba_from_base64(data_str: str) -> Image.Image:
    """Загружает изображение логотипа с сохранением альфа-канала RGBA."""
    b64_data = data_str.split(",", 1)[1] if "," in data_str else data_str
    try:
        raw_bytes = base64.b64decode(b64_data)
    except Exception as e:
        raise HTTPException(status_code=400, detail="Некорректная кодировка base64 логотипа.") from e
    if len(raw_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=400, detail="Размер файла логотипа превышает 5 МБ.")
    try:
        pil_img = Image.open(io.BytesIO(raw_bytes))
        pil_img.verify()
        return Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
    except Exception as e:
        raise HTTPException(status_code=400, detail="Логотип не является допустимым изображением.") from e


def resolve_image_data(image_data: str) -> Image.Image:
    """Загружает изображение из sample:<name> или Base64 Data URL."""
    if image_data.startswith("sample:"):
        sample_name = image_data.split(":", 1)[1]
        sample_path = SAMPLES_DIR / f"{sample_name}.png"
        if not sample_path.exists():
            raise HTTPException(status_code=400, detail=f"Сэмпл {sample_name} не найден.")
        return load_pil_from_base64_or_bytes(sample_path.read_bytes())
    return load_pil_from_base64_or_bytes(image_data)


# -------------------------------------------------------------
# Эндпоинты API
# -------------------------------------------------------------
@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    """Ошибки проверки данных отдаём обычной строкой, а не списком объектов
    (иначе в браузере вместо текста появляется [object Object])."""
    parts = []
    for err in exc.errors():
        where = ".".join(str(x) for x in err.get("loc", [])[1:]) or "запрос"
        parts.append(f"{where}: {err.get('msg', 'ошибка')}")
    return JSONResponse(status_code=422, content={"detail": "; ".join(parts)})


@app.post("/api/embed")
def api_embed(req: EmbedRequest):
    """Внедрение водяного знака:
    - LSB: гибридное шифрование AES-256-GCM + RSA-2048 OAEP, запись в младшие биты RGB.
    - DCT: симметричное шифрование AES-256-GCM по паролю, модуляция коэффициентов (2,1) и (1,2) в блоках 8x8 канала Y.
    """
    if req.image_data.startswith("sample:"):
        sample_name = req.image_data.split(":", 1)[1]
        sample_path = SAMPLES_DIR / f"{sample_name}.png"
        if not sample_path.exists():
            raise HTTPException(status_code=400, detail=f"Сэмпл {sample_name} не найден.")
        pil_img = load_pil_from_base64_or_bytes(sample_path.read_bytes())
    else:
        pil_img = load_pil_from_base64_or_bytes(req.image_data)

    cover_arr = np.array(pil_img, dtype=np.uint8)
    method = req.method.lower()

    try:
        if method == "lsb":
            # Гибридная криптография: сессионный ключ AES зашифрован RSA-2048
            payload, private_key_pem = encrypt_lsb_hybrid(req.message)
            watermarked_arr, info = embed_lsb(cover_arr, payload)
            # Извлекаем сырые биты для BER атак
            raw_bits_sample = extract_lsb_raw_bits(watermarked_arr)[:1000].tolist()
        elif method == "dct":
            if not req.passphrase:
                raise ValueError("Для метода DCT укажите парольную фразу шифрования.")
            payload = encrypt_dct_symmetric(req.message, req.passphrase)
            watermarked_arr, info = embed_dct(
                cover_arr,
                payload,
                strength=req.strength,
                repetition=DEFAULT_PAYLOAD_REPETITION,
            )
            private_key_pem = None
            raw_bits_sample = extract_dct_raw_bits(watermarked_arr)[:1000].tolist()
        else:
            raise HTTPException(status_code=400, detail="Неподдерживаемый метод.")

        metrics = compute_all_metrics(cover_arr, watermarked_arr)

        return {
            "success": True,
            "method": method,
            "watermarked_image": array_to_base64_png(watermarked_arr),
            "difference_image": metrics["difference_image"],
            "metrics": {
                "mse": metrics["mse"],
                "psnr": metrics["psnr"],
                "ssim": metrics["ssim"],
            },
            "payload_size": info["payload_size_bytes"],
            "capacity_used": info["capacity_used_pct"],
            "private_key_pem": private_key_pem,
            "raw_bits_sample": raw_bits_sample,
            "image_dims": {"width": pil_img.width, "height": pil_img.height},
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Внутренняя ошибка встраивания: {str(e)}"
        ) from e


@app.post("/api/extract")
def api_extract(req: ExtractRequest):
    """Извлечение и расшифрование скрытого сообщения."""
    pil_img = load_pil_from_base64_or_bytes(req.image_data)
    img_arr = np.array(pil_img, dtype=np.uint8)
    method = req.method.lower()

    try:
        if method == "lsb":
            if not req.private_key_pem or not req.private_key_pem.strip():
                raise ValueError("Не передан закрытый ключ RSA для LSB расшифрования.")
            payload_bytes = extract_lsb_payload(img_arr)
            decrypted_message = decrypt_lsb_hybrid(payload_bytes, req.private_key_pem)
        elif method == "dct":
            if not req.passphrase:
                raise ValueError("Не указана парольная фраза для DCT расшифрования.")
            payload_bytes = extract_dct_payload(img_arr)
            decrypted_message = decrypt_dct_symmetric(payload_bytes, req.passphrase)
        else:
            raise HTTPException(status_code=400, detail="Неверный метод.")

        return {
            "success": True,
            "method": method,
            "message": decrypted_message,
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Ошибка извлечения водяного знака: {str(e)}",
        ) from e


@app.post("/api/attack")
def api_attack(req: AttackRequest):
    """Атака на изображение. BER считается честно: для каждого метода на картинке,
    где знак этого метода реально есть. Статус «жив/разрушен» берётся по настоящему
    знаку пользователя, если переданы ключ или пароль."""
    pil_img = load_pil_from_base64_or_bytes(req.image_data)
    orig_arr = np.array(pil_img, dtype=np.uint8)

    attack_type = (req.attack_type or "").lower()
    attack_type = ATTACK_ALIASES.get(attack_type, attack_type)
    if attack_type not in ("jpeg", "noise", "blur", "resize"):
        raise HTTPException(status_code=400, detail=f"Неизвестный тип атаки: {req.attack_type}")

    params = req.params or {}
    method = (req.method or "lsb").lower()
    if method not in ("lsb", "dct"):
        method = "lsb"
    key = (req.private_key_pem or "").strip()
    phrase = req.passphrase or ""
    have_secret = bool(key) if method == "lsb" else bool(phrase)

    try:
        attacked_arr = apply_attack(orig_arr, attack_type, params)

        # Честное сравнение LSB и DCT на этой же картинке
        dual = evaluate_image_attack(
            orig_arr, attack_type, params,
            method=method, private_key_pem=key, passphrase=phrase,
        )

        if have_secret:
            # Проверяем настоящий знак пользователя
            real = evaluate_attacks_survival(
                attacked_arr, method=method, passphrase=phrase, private_key_pem=key,
            )
            alive = real["lsb_alive"] if method == "lsb" else real["dct_alive"]
            recovered = real["recovered_message"]
        else:
            alive = dual[f"{method}_alive"]
            recovered = None

        metrics = compute_all_metrics(orig_arr, attacked_arr)

        return {
            "success": True,
            "original_image": array_to_base64_png(orig_arr),
            "attacked_image": array_to_base64_png(attacked_arr),
            "attack_type": attack_type,
            "lsb_ber": dual["lsb_ber"],
            "dct_ber": dual["dct_ber"],
            "lsb_alive": dual["lsb_alive"],
            "dct_alive": dual["dct_alive"],
            "status_text": "знак жив" if alive else "знак разрушен",
            "recovered_message": recovered,
            "metrics": {
                "mse": metrics["mse"],
                "psnr": metrics["psnr"],
                "ssim": metrics["ssim"],
            },
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка атаки: {str(e)}") from e


@app.post("/api/attack-suite")
def api_attack_suite(req: AttackSuiteRequest):
    """Запускает набор из 11 атак одновременно на LSB и DCT для одного изображения и сообщения."""
    pil_img = resolve_image_data(req.image_data)
    base_arr = np.array(pil_img, dtype=np.uint8)

    try:
        suite = run_attack_suite(
            base_arr,
            message=req.message,
            passphrase=req.passphrase or "wmlab-test",
            dct_strength=req.strength,
        )
        return {
            "success": True,
            "message_used": suite["message_used"],
            "strength": suite["strength"],
            "results": suite["results"],
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка серии атак: {str(e)}") from e


@app.post("/api/strength-sweep")
def api_strength_sweep(req: StrengthSweepRequest):
    """Измеряет PSNR и BER (после JPEG Q=75) для DCT при разной силе встраивания."""
    pil_img = resolve_image_data(req.image_data)
    base_arr = np.array(pil_img, dtype=np.uint8)

    strengths = req.strengths or [15.0, 25.0, 35.0, 50.0, 70.0]
    for s in strengths:
        if s < 5.0 or s > 100.0:
            raise HTTPException(status_code=400, detail="Сила встраивания Δ должна быть от 5 до 100.")

    try:
        sweep = run_strength_sweep(
            base_arr,
            message=req.message,
            passphrase=req.passphrase or "wmlab-test",
            strengths=strengths,
            jpeg_quality=req.jpeg_quality,
        )
        return {
            "success": True,
            "message_used": sweep["message_used"],
            "jpeg_quality": sweep["jpeg_quality"],
            "points": sweep["points"],
            "conclusion": sweep["conclusion"],
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка анализа силы DCT: {str(e)}") from e


@app.post("/api/steganalysis")
def api_steganalysis(req: SteganalysisRequest):
    """Стеганоанализ: битовые плоскости LSB (до/после) и χ²-тест пар значений (PoV)."""
    cover_pil = resolve_image_data(req.cover_image)
    cover_arr = np.array(cover_pil, dtype=np.uint8)

    wm_arr = None
    if req.watermarked_image:
        wm_pil = resolve_image_data(req.watermarked_image)
        wm_arr = np.array(wm_pil, dtype=np.uint8)

    try:
        res = analyze_steganalysis(
            cover_arr,
            watermarked_arr=wm_arr,
            target_mode=req.target_mode,
            message=req.message,
            passphrase=req.passphrase or "wmlab-test",
        )
        return {"success": True, **res}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка стеганоанализа: {str(e)}") from e


@app.post("/api/embed-visible")
def api_embed_visible(req: VisibleEmbedRequest):
    """Нанесение видимого водяного знака (текст/логотип) + опциональная комбинация со скрытым."""
    cover_pil = resolve_image_data(req.image_data)
    cover_arr = np.array(cover_pil, dtype=np.uint8)

    logo_pil = None
    if req.watermark_type == "logo":
        if not req.logo_data:
            raise HTTPException(status_code=400, detail="Загрузите логотип для выбранного режима.")
        logo_pil = load_rgba_from_base64(req.logo_data)

    try:
        # Сначала наносим видимый знак, чтобы не затереть скрытую полезную нагрузку
        visible_arr = apply_visible_watermark(
            cover_arr,
            watermark_type=req.watermark_type,
            text=req.text,
            logo_pil=logo_pil,
            position=req.position,
            opacity=req.opacity,
        )

        final_arr = visible_arr
        private_key_pem = None
        combo = req.combo_invisible.lower()

        if combo != "none":
            secret = (req.secret_message or "").strip()
            if not secret:
                raise ValueError("Введите секретное сообщение для комбинированного сокрытия.")
            if combo == "lsb":
                payload, private_key_pem = encrypt_lsb_hybrid(secret)
                final_arr, _ = embed_lsb(visible_arr, payload)
            elif combo == "dct":
                phrase = (req.passphrase or "").strip()
                if not phrase:
                    raise ValueError("Укажите парольную фразу для скрытого DCT-слоя.")
                payload = encrypt_dct_symmetric(secret, phrase)
                final_arr, _ = embed_dct(
                    visible_arr,
                    payload,
                    strength=req.strength,
                    repetition=DEFAULT_PAYLOAD_REPETITION,
                )

        metrics = compute_all_metrics(cover_arr, final_arr)
        return {
            "success": True,
            "method": "visible",
            "combo_invisible": combo,
            "watermarked_image": array_to_base64_png(final_arr),
            "difference_image": metrics["difference_image"],
            "metrics": {
                "mse": metrics["mse"],
                "psnr": metrics["psnr"],
                "ssim": metrics["ssim"],
            },
            "private_key_pem": private_key_pem,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка видимого знака: {str(e)}") from e


@app.post("/api/encrypt-image")
def api_encrypt_image(req: EncryptImageRequest):
    """Сравнительное блочное шифрование изображений (ECB, CBC, CTR)."""
    if req.image_data.startswith("sample:"):
        sample_name = req.image_data.split(":", 1)[1]
        sample_path = SAMPLES_DIR / f"{sample_name}.png"
        if not sample_path.exists():
            raise HTTPException(status_code=400, detail=f"Сэмпл {sample_name} не найден.")
        pil_img = load_pil_from_base64_or_bytes(sample_path.read_bytes())
    else:
        pil_img = load_pil_from_base64_or_bytes(req.image_data)

    orig_arr = np.array(pil_img, dtype=np.uint8)
    orig_entropy = shannon_entropy(orig_arr)
    orig_corr = adjacent_pixel_correlation(orig_arr)
    orig_hist = compute_histogram_bins(orig_arr)

    res = encrypt_image_mode(pil_img, req.mode)

    return {
        "success": True,
        "mode": res["mode"],
        "original_image": pil_to_base64_png(pil_img),
        "encrypted_image": res["image_data"],
        "original_entropy": orig_entropy,
        "encrypted_entropy": res["entropy"],
        "original_correlation": orig_corr,
        "encrypted_correlation": res["correlation"],
        "original_histogram": orig_hist,
        "encrypted_histogram": res["histogram"],
    }


@app.get("/api/capacity")
def api_capacity(width: int = 512, height: int = 512, method: str = "dct", strength: float = 35.0):
    """Возвращает точную расчетную емкость водяного знака для заданного разрешения."""
    # Приводим к кратным 8
    w = width - (width % 8)
    h = height - (height % 8)

    if method == "lsb":
        total_bits = w * h * 3
        max_bytes = (total_bits - 32) // 8
        # С учетом RSA-2048 (256) + nonce (12) + tag (16) = 284 байт
        max_chars = min(MAX_MESSAGE_LEN, max(0, max_bytes - 285))
        return {
            "method": "lsb",
            "width": w,
            "height": h,
            "max_payload_bytes": max_bytes,
            "max_chars": max_chars,
        }
    else:
        cap = get_dct_capacity(h, w, repetition=DEFAULT_PAYLOAD_REPETITION)
        return {
            "method": "dct",
            "width": w,
            "height": h,
            "total_blocks": cap["total_blocks"],
            "max_payload_bytes": cap["max_payload_bytes"],
            "max_chars": min(MAX_MESSAGE_LEN, cap["max_message_chars"]),
        }


@app.get("/api/sample-images")
def api_sample_images():
    """Возвращает список встроенных сэмплов изображений."""
    samples = []
    if SAMPLES_DIR.exists():
        for file in SAMPLES_DIR.glob("*.png"):
            label = "Фото-пейзаж (для водяных знаков)" if "cover" in file.stem else "Плоские цветовые зоны (для ECB теста)"
            try:
                b64 = base64.b64encode(file.read_bytes()).decode("utf-8")
                samples.append({
                    "id": file.stem,
                    "label": label,
                    "url": f"data:image/png;base64,{b64}",
                })
            except Exception:
                pass
    return {"samples": samples}


# Монтирование статических файлов
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def read_root():
    """Главная страница приложения."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "WaterMark Lab API is running. static/index.html not found yet."}
