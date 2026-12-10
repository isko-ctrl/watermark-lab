"""Pytest тесты для Phase 1 (набор атак /api/attack-suite и анализ силы DCT /api/strength-sweep)."""

from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


def test_attack_suite_endpoint():
    """Проверяет POST /api/attack-suite для всех 11 атак на сэмпле cover."""
    resp = client.post(
        "/api/attack-suite",
        json={
            "image_data": "sample:cover",
            "message": "Phase1 Suite Test",
            "passphrase": "suite-password",
            "strength": 35.0,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    results = data["results"]
    assert len(results) == 11

    expected_ids = {
        "jpeg_90", "jpeg_75", "jpeg_50",
        "noise_5", "noise_15",
        "blur_1", "blur_2",
        "resize_75", "resize_50",
        "crop_10", "rotate_2",
    }
    assert {r["id"] for r in results} == expected_ids

    by_id = {r["id"]: r for r in results}
    # JPEG Q=90 обязан разрушить LSB и сохранить DCT
    assert by_id["jpeg_90"]["lsb_ber"] > 0.3
    assert by_id["jpeg_90"]["lsb_alive"] is False
    assert by_id["jpeg_90"]["dct_ber"] < 0.1
    assert by_id["jpeg_90"]["dct_alive"] is True

    # Размытие r=1 обязано разрушить LSB
    assert by_id["blur_1"]["lsb_alive"] is False


def test_strength_sweep_endpoint():
    """Проверяет POST /api/strength-sweep для сил 15, 25, 35, 50, 70."""
    resp = client.post(
        "/api/strength-sweep",
        json={
            "image_data": "sample:cover",
            "message": "Sweep Test",
            "passphrase": "sweep-password",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["jpeg_quality"] == 75
    points = data["points"]
    assert [p["strength"] for p in points] == [15.0, 25.0, 35.0, 50.0, 70.0]

    # С ростом силы возмущения PSNR должен монотонно падать
    psnrs = [p["psnr"] for p in points]
    assert psnrs == sorted(psnrs, reverse=True), f"Ожидалось падение PSNR с ростом Δ: {psnrs}"
    assert isinstance(data["conclusion"], str) and len(data["conclusion"]) > 10


def test_phase1_validation_error_is_plain_string():
    """Ошибки валидации всегда должны возвращаться строкой detail."""
    resp = client.post("/api/strength-sweep", json={"image_data": "sample:cover", "strengths": [200.0]})
    assert resp.status_code == 400
    assert isinstance(resp.json()["detail"], str)
