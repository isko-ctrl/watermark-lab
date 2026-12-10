"""Скрипт генерации встроенных тестовых изображений для WaterMark Lab."""

import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

SAMPLES_DIR = Path(__file__).resolve().parent / "app" / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


def generate_cover_image(path: Path, size: int = 512):
    """Генерирует высококачественное изображение с закатом, горами и градиентом для сокрытия знаков."""
    img = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(img)

    # Небо с закатным градиентом (orange #ff9a5a -> magenta #c94b9b -> indigo #3b3fd8)
    for y in range(size // 2):
        t = y / (size / 2)
        r = int(255 * (1 - t) + 59 * t)
        g = int(154 * (1 - t) + 63 * t)
        b = int(90 * (1 - t) + 216 * t)
        draw.line([(0, y), (size, y)], fill=(r, g, b))

    # Солнце
    draw.ellipse([(size // 2 - 45, 120), (size // 2 + 45, 210)], fill=(255, 240, 180))

    # Горы на заднем плане (полигоны)
    mountains = [
        (0, size // 2),
        (70, 190),
        (150, 240),
        (230, 170),
        (320, 250),
        (400, 180),
        (size, size // 2),
        (size, size),
        (0, size),
    ]
    draw.polygon(mountains, fill=(40, 25, 65))

    # Водная гладь внизу с отражениями
    water_start = size // 2
    for y in range(water_start, size):
        t = (y - water_start) / (size - water_start)
        r = int(35 * (1 - t) + 15 * t)
        g = int(25 * (1 - t) + 20 * t)
        b = int(75 * (1 - t) + 40 * t)
        draw.line([(0, y), (size, y)], fill=(r, g, b))

    # Добавляем немного текстурных рябей
    for y in range(water_start + 10, size, 8):
        wave_color = (int(180 - y / 5), 80, 130)
        draw.line([(size // 2 - 60 + (y % 15), y), (size // 2 + 60 - (y % 15), y)], fill=wave_color, width=2)

    img.save(path, format="PNG")
    print(f"Created cover image: {path} ({size}x{size})")


def generate_flat_pattern(path: Path, size: int = 512):
    """Генерирует изображение с большими плоскими цветовыми областями для демонстрации утечки в режиме ECB.

    По аналогии со знаменитым пингвином Tux: плоские блоки 16 байт в ECB шифруются одинаково,
    поэтому силуэт и контуры остаются абсолютно видимыми.
    """
    img = Image.new("RGB", (size, size), color=(240, 242, 248))
    draw = ImageDraw.Draw(img)

    # Большой центральный щит / фигура криптографии
    # Внешний контур
    draw.rounded_rectangle([(80, 60), (size - 80, size - 80)], radius=40, fill=(35, 45, 85))

    # Внутренний щит
    draw.rounded_rectangle([(110, 90), (size - 110, size - 110)], radius=30, fill=(201, 75, 155))

    # Символ ключа / замка с плоской заливкой
    # Кольцо замка
    draw.ellipse([(190, 140), (size - 190, 260)], outline=(255, 154, 90), width=32)
    # Тело замка
    draw.rectangle([(160, 230), (size - 160, size - 160)], fill=(255, 154, 90))
    # Скважина замка
    draw.ellipse([(236, 270), (276, 310)], fill=(35, 45, 85))
    draw.polygon([(246, 300), (266, 300), (272, 345), (240, 345)], fill=(35, 45, 85))

    # Четыре контрастных угловых квадрата
    draw.rectangle([(20, 20), (60, 60)], fill=(59, 63, 216))
    draw.rectangle([(size - 60, 20), (size - 20, 60)], fill=(59, 63, 216))
    draw.rectangle([(20, size - 60), (60, size - 20)], fill=(59, 63, 216))
    draw.rectangle([(size - 60, size - 60), (size - 20, size - 20)], fill=(59, 63, 216))

    img.save(path, format="PNG")
    print(f"Created flat pattern image: {path} ({size}x{size})")


if __name__ == "__main__":
    generate_cover_image(SAMPLES_DIR / "cover.png")
    generate_flat_pattern(SAMPLES_DIR / "flat_pattern.png")
