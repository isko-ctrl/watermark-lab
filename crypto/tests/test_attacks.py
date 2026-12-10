"""Тесты вкладки «Атаки». Положи файл в папку tests/ проекта и запусти:
    python -m pytest tests/test_attacks.py -q
"""
import numpy as np
from app.watermarking.attacks import evaluate_image_attack


def make_cover(w=512, h=512):
    rng = np.random.default_rng(0)
    y, x = np.mgrid[0:h, 0:w]
    base = 110 + 60 * np.sin(x / 37.0) * np.cos(y / 29.0)
    arr = np.stack([base + 30, base, base - 30], axis=-1) + rng.normal(0, 6, (h, w, 3))
    return np.clip(arr, 0, 255).astype(np.uint8)


def test_no_attack_keeps_both_marks():
    r = evaluate_image_attack(make_cover(), "noise", {"sigma": 0})
    assert r["lsb_ber"] == 0.0 and r["dct_ber"] == 0.0
    assert r["lsb_alive"] and r["dct_alive"]


def test_jpeg90_breaks_lsb_but_not_dct():
    r = evaluate_image_attack(make_cover(), "jpeg", {"quality": 90})
    assert r["lsb_ber"] > 0.3
    assert r["dct_ber"] < 0.1
    assert r["dct_alive"] and not r["lsb_alive"]


def test_blur_breaks_lsb():
    r = evaluate_image_attack(make_cover(), "blur", {"radius": 1.0})
    assert r["lsb_ber"] > 0.3 and not r["lsb_alive"]
