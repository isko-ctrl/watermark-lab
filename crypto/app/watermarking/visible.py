"""Модуль видимых водяных знаков (текст или логотип с прозрачностью).

Поддерживает:
- Текстовую метку с тенью для читаемости на любом фоне
- Загружаемый логотип (PNG/RGBA с сохранением альфа-канала)
- Позиционирование (углы, центр, диагональная плитка)
- Регулируемую непрозрачность (opacity)
"""

from __future__ import annotations
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _load_unicode_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Загружает системный шрифт с поддержкой кириллицы, с фолбеком на встроенный."""
    candidates = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _compute_xy(
    canvas_w: int,
    canvas_h: int,
    item_w: int,
    item_h: int,
    position: str,
    margin: int,
) -> tuple[int, int]:
    """Вычисляет координаты (x, y) для вставки метки."""
    pos = (position or "bottom-right").lower()
    if pos == "top-left":
        return margin, margin
    if pos == "top-right":
        return max(0, canvas_w - item_w - margin), margin
    if pos == "bottom-left":
        return margin, max(0, canvas_h - item_h - margin)
    if pos == "center":
        return max(0, (canvas_w - item_w) // 2), max(0, (canvas_h - item_h) // 2)
    # bottom-right по умолчанию
    return max(0, canvas_w - item_w - margin), max(0, canvas_h - item_h - margin)


def apply_visible_watermark(
    cover_rgb: np.ndarray,
    watermark_type: str = "text",
    text: str = "© WaterMark Lab 2026",
    logo_pil: Image.Image | None = None,
    position: str = "bottom-right",
    opacity: float = 0.45,
) -> np.ndarray:
    """Наносит видимый водяной знак поверх RGB изображения и возвращает RGB uint8."""
    base_rgba = Image.fromarray(cover_rgb, mode="RGB").convert("RGBA")
    w, h = base_rgba.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    alpha_scale = max(0.05, min(1.0, float(opacity)))
    margin = max(12, int(min(w, h) * 0.04))
    pos = (position or "bottom-right").lower()

    if watermark_type == "logo":
        if logo_pil is None:
            raise ValueError("Загрузите изображение логотипа для режима «Логотип».")
        logo = logo_pil.convert("RGBA")
        target_w = max(32, min(int(w * 0.28), logo.width if logo.width > 32 else int(w * 0.22)))
        if logo.width > 0:
            scale = target_w / logo.width
            target_h = max(16, int(logo.height * scale))
            logo = logo.resize((target_w, target_h), Image.Resampling.LANCZOS)

        # Масштабируем альфа-канал логотипа на заданную непрозрачность
        r, g, b, a = logo.split()
        a = a.point(lambda p: int(p * alpha_scale))
        logo = Image.merge("RGBA", (r, g, b, a))

        if pos == "tile":
            step_x = max(logo.width + margin * 2, w // 3)
            step_y = max(logo.height + margin * 2, h // 3)
            for y0 in range(margin, h, step_y):
                for x0 in range(margin, w, step_x):
                    overlay.alpha_composite(logo, (x0, y0))
        else:
            x, y = _compute_xy(w, h, logo.width, logo.height, pos, margin)
            overlay.alpha_composite(logo, (x, y))
    else:
        wm_text = (text or "").strip()
        if not wm_text:
            raise ValueError("Введите текст видимого водяного знака.")

        font_size = max(16, int(min(w, h) * 0.055))
        font = _load_unicode_font(font_size)
        draw = ImageDraw.Draw(overlay)
        bbox = draw.textbbox((0, 0), wm_text, font=font)
        tw = max(1, bbox[2] - bbox[0])
        th = max(1, bbox[3] - bbox[1])

        # Если текст шире 85% кадра — уменьшаем кегль
        while tw > w * 0.85 and font_size > 12:
            font_size = max(12, int(font_size * 0.85))
            font = _load_unicode_font(font_size)
            bbox = draw.textbbox((0, 0), wm_text, font=font)
            tw = max(1, bbox[2] - bbox[0])
            th = max(1, bbox[3] - bbox[1])

        fg_alpha = int(round(255 * alpha_scale))
        shadow_alpha = int(round(160 * alpha_scale))

        if pos == "tile":
            step_x = max(tw + 48, w // 2)
            step_y = max(th + 56, h // 3)
            for row_idx, y0 in enumerate(range(margin, h - th, step_y)):
                x_shift = (step_x // 3) if (row_idx % 2 == 1) else 0
                for x0 in range(margin + x_shift, w - 20, step_x):
                    draw.text((x0 + 2, y0 + 2), wm_text, font=font, fill=(10, 12, 24, shadow_alpha))
                    draw.text((x0, y0), wm_text, font=font, fill=(255, 255, 255, fg_alpha))
        else:
            x, y = _compute_xy(w, h, tw, th, pos, margin)
            # Мягкая контрастная подложка-тень + белый текст
            draw.text((x + 2, y + 2), wm_text, font=font, fill=(10, 12, 24, shadow_alpha))
            draw.text((x, y), wm_text, font=font, fill=(255, 255, 255, fg_alpha))

    composited = Image.alpha_composite(base_rgba, overlay).convert("RGB")
    return np.array(composited, dtype=np.uint8)
