"""Smoke test a newly created disposable container on loopback. No external API."""
import io
import secrets
import sys
import time
import httpx
from PIL import Image, ImageDraw, ImageFont

port = int(sys.argv[1])
client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20, trust_env=False)
for _ in range(60):
    try:
        if client.get("/health").is_success:
            break
    except httpx.TransportError:
        pass
    time.sleep(1)
else:
    raise RuntimeError("Server did not start")

assert not client.get("/api/auth/setup/check").raise_for_status().json()["setup_complete"]
user = dict(username="librarytest", password=secrets.token_urlsafe(32), email="team@example.invalid")
client.post("/api/auth/setup/initial-user", json=user).raise_for_status()
client.post("/api/auth/login", json=user).raise_for_status()
token = client.get("/api/csrf-token").raise_for_status().json()["csrf_token"]
client.headers["X-CSRF-Token"] = token
image = Image.new("RGB", (1100, 250), "white")
ImageDraw.Draw(image).text((45, 50), "ARCHIVE SAMPLE", fill="black", font=ImageFont.load_default(size=92))
for ext, mime in [("png", "image/png"), ("pdf", "application/pdf")]:
    buf = io.BytesIO()
    image.save(buf, format=ext.upper())
    response = client.post("/api/documents/upload", files={"file": (f"fixture.{ext}", buf.getvalue(), mime)})
    assert response.is_success, response.text
for _ in range(60):
    data = client.get("/api/library/", params={"q": "ARCHIVE SAMPLE"}).raise_for_status().json()
    if data["counts"]["all"] == 2:
        break
    time.sleep(1)
assert {x["filename"] for x in data["items"]} == {"fixture.pdf", "fixture.png"}, data
assert all(x["status"] == "Review" for x in data["items"])
for item in data["items"]:
    content = client.get(f"/api/documents/{item['id']}/download").raise_for_status().content
    assert len(content) == item["size"]
print("PASS: new account, login, two uploads, OCR, archive search and both downloads")

if "--browser" in sys.argv:
    import os
    import subprocess
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / "tests/browser/check.cjs"
    subprocess.run(["node", str(script), str(port)], check=True,
                   env={**os.environ, "FIXTURE_PASSWORD": user["password"]})
