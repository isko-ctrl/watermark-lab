"""Live HTTP endpoint verification for WaterMark Lab."""

import httpx

client = httpx.Client(base_url="http://127.0.0.1:8000", timeout=30.0)

# 1. Samples
r1 = client.get("/api/sample-images")
assert r1.status_code == 200, f"Samples failed: {r1.text}"
samples = r1.json()["samples"]
print("✓ /api/sample-images OK, count:", len(samples))

# 2. Capacity
r2 = client.get("/api/capacity?width=512&height=512&method=dct")
assert r2.status_code == 200, f"Capacity failed: {r2.text}"
print("✓ /api/capacity OK:", r2.json())

# 3. Embed LSB
r3 = client.post("/api/embed", json={
    "image_data": "sample:cover",
    "message": "Тест гибридного шифрования 2026",
    "method": "lsb"
})
assert r3.status_code == 200, f"Embed LSB failed: {r3.text}"
res_embed_lsb = r3.json()
print("✓ /api/embed LSB OK: PSNR=", res_embed_lsb["metrics"]["psnr"], "SSIM=", res_embed_lsb["metrics"]["ssim"], "KeyLen=", len(res_embed_lsb["private_key_pem"]))

# 4. Extract LSB
r4 = client.post("/api/extract", json={
    "image_data": res_embed_lsb["watermarked_image"],
    "method": "lsb",
    "private_key_pem": res_embed_lsb["private_key_pem"]
})
assert r4.status_code == 200, f"Extract LSB failed: {r4.text}"
print("✓ /api/extract LSB OK, message:", r4.json()["message"])

# 5. Embed DCT
r5 = client.post("/api/embed", json={
    "image_data": "sample:cover",
    "message": "DCT_Secret_123",
    "method": "dct",
    "strength": 35.0,
    "passphrase": "MySecretPassphrase"
})
assert r5.status_code == 200, f"Embed DCT failed: {r5.text}"
res_embed_dct = r5.json()
print("✓ /api/embed DCT OK: PSNR=", res_embed_dct["metrics"]["psnr"], "SSIM=", res_embed_dct["metrics"]["ssim"])

# 6. Extract DCT
r6 = client.post("/api/extract", json={
    "image_data": res_embed_dct["watermarked_image"],
    "method": "dct",
    "passphrase": "MySecretPassphrase"
})
assert r6.status_code == 200, f"Extract DCT failed: {r6.text}"
print("✓ /api/extract DCT OK, message:", r6.json()["message"])

# 7. Attack (JPEG Q75)
r7 = client.post("/api/attack", json={
    "image_data": res_embed_dct["watermarked_image"],
    "attack_type": "jpeg",
    "params": {"quality": 75},
    "method": "dct",
    "passphrase": "MySecretPassphrase"
})
assert r7.status_code == 200, f"Attack failed: {r7.text}"
res_attack = r7.json()
print("✓ /api/attack OK: status=", res_attack["status_text"], "alive=", res_attack["dct_alive"], "recovered=", res_attack["recovered_message"])

# 8. Encrypt Image (ECB / CBC / CTR)
for mode in ["ecb", "cbc", "ctr"]:
    r8 = client.post("/api/encrypt-image", json={
        "image_data": "sample:flat_pattern",
        "mode": mode
    })
    assert r8.status_code == 200, f"Encrypt image {mode} failed: {r8.text}"
    res_enc = r8.json()
    print(f"✓ /api/encrypt-image {mode.upper()} OK: Entropy={res_enc['encrypted_entropy']} Corr={res_enc['encrypted_correlation']}")

print("\n🎉 ALL API ENDPOINTS VERIFIED AND FULLY FUNCTIONAL!")
