"""main.py ルーター分割の構造不変性テスト

分割前に保存した /openapi.json のパス一覧（fixtures/openapi_paths.json）と
分割後のパス・メソッドが完全一致することを検証する。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def client():
    from app.main import app

    return TestClient(app)


def test_openapi_paths_match_pre_split_baseline(client):
    expected = json.loads((FIXTURES / "openapi_paths.json").read_text(encoding="utf-8"))
    schema = client.get("/openapi.json").json()
    actual = {p: sorted(m.keys()) for p, m in schema["paths"].items()}
    assert actual == expected


def test_main_module_is_slim():
    """main.py が初期化専用に縮小されていること（コーディング規約: 800行上限の遵守確認）"""
    main_path = Path(__file__).resolve().parents[1] / "app" / "main.py"
    line_count = len(main_path.read_text(encoding="utf-8").splitlines())
    assert line_count <= 200, f"main.py が肥大化しています: {line_count}行"


def test_download_endpoints_validate_id_format(client):
    for url in (
        "/api/presentation/download/invalid-id",
        "/api/excel/download/invalid-id",
        "/api/image/download/invalid-id",
        "/api/image/invalid-id",
    ):
        assert client.get(url).status_code == 400, url


def test_download_endpoints_return_404_for_missing(client):
    for url in (
        "/api/presentation/download/aaaaaaaaaaaa",
        "/api/excel/download/aaaaaaaaaaaa",
        "/api/image/download/aaaaaaaaaaaa",
        "/api/image/aaaaaaaaaaaa",
    ):
        assert client.get(url).status_code == 404, url
