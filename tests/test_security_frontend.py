import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import app


ROOT = Path(__file__).resolve().parents[1]


def request(method, path, **kwargs):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(send())


def test_security_headers_and_request_size_limit():
    response = request("GET", "/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    oversized = request("POST", "/api/query", content=b"x" * 16_385,
                        headers={"content-type": "application/json"})
    assert oversized.status_code == 413
    invalid_plan = request("POST", "/api/query", json={"question": "Aplicar plan", "plan_override": {
        "indicator": "ipc", "territories": ["Madrid"], "territorial_level": "national",
    }})
    assert invalid_plan.json()["status"] == "ambiguous"


def test_frontend_has_modes_plan_editor_exports_and_accessibility():
    html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    script = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
    for identifier in ("modes", "plan-editor", "print", "linkedin", "previous", "reset"):
        assert f'id="{identifier}"' in html
    assert 'class="skip"' in html and 'role="status"' in html and ':focus-visible' in (
        ROOT / "frontend/style.css").read_text(encoding="utf-8")
    assert "window.print()" in script and "plan_override" in script


def test_chart_aria_description_uses_real_values():
    # La descripción accesible que ECharts genera por defecto incluye el
    # índice de la categoría en el eje X: para un solo periodo decía
    # «the data for 2026-01-01 is 0, 33822» aunque el valor fuera 33.822.
    # `draw()` fija una descripción explícita con los valores reales, que
    # ECharts usa en vez de generar la suya.
    script = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
    assert "label: { description }" in script
    assert "const description = `${result.chart.title}. ${result.answer}`" in script


def test_repository_contains_no_common_secret_assignments():
    files = [*ROOT.glob("app/*.py"), *ROOT.glob("frontend/*.js"), ROOT / ".env.example"]
    content = "\n".join(path.read_text(encoding="utf-8") for path in files)
    assert "sk-proj-" not in content
    assert "AIzaSy" not in content
