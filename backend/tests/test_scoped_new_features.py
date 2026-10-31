"""Scoped API validation tests for new photo/video controls and source archive endpoint."""

import io
import os
import sys
import uuid
import zipfile
from pathlib import Path

import pytest
import requests
from pydantic import ValidationError

sys.path.append(str(Path(__file__).resolve().parents[1]))
from server import PhotoGenerationRequest, VideoGenerationRequest


BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
API_BASE = f"{BASE_URL}/api"
TARGET_CHARACTER_ID = "b6a10639-deff-4278-b526-a533d4667163"


@pytest.fixture(scope="session")
def api_client():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL non impostata: test contro il server avviato saltati")
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


# module: model-level validation to avoid real generation submits
def test_photo_generation_request_model_accepts_only_1_3_5_and_theme_len_constraints():
    valid = PhotoGenerationRequest(count=3, theme="Tema italiano valido")
    assert valid.count == 3
    assert valid.theme == "Tema italiano valido"

    with pytest.raises(ValidationError):
        PhotoGenerationRequest(count=2, theme="Tema italiano valido")
    with pytest.raises(ValidationError):
        PhotoGenerationRequest(count=1, theme="ab")
    with pytest.raises(ValidationError):
        PhotoGenerationRequest(count=1, theme="x" * 601)


# module: model-level validation to avoid real generation submits
def test_video_generation_request_model_accepts_only_3_5_and_photo_id_required():
    valid = VideoGenerationRequest(photo_id="photo-id", duration=5)
    assert valid.duration == 5
    assert valid.photo_id == "photo-id"

    with pytest.raises(ValidationError):
        VideoGenerationRequest(photo_id="photo-id", duration=4)
    with pytest.raises(ValidationError):
        VideoGenerationRequest(photo_id="", duration=3)


# module: endpoint request validation without triggering generation
@pytest.mark.parametrize(
    "payload",
    [
        {"count": 2, "theme": "Lago di Como"},
        {"count": 1, "theme": "ab"},
        {"count": 5, "theme": "  "},
    ],
)
def test_generate_photos_rejects_invalid_payloads(api_client, payload):
    response = api_client.post(
        f"{API_BASE}/characters/{TARGET_CHARACTER_ID}/generate-photos",
        json=payload,
        timeout=30,
    )
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    assert isinstance(data["detail"], list)


# module: endpoint request validation without triggering generation
def test_generate_video_rejects_invalid_duration(api_client):
    response = api_client.post(
        f"{API_BASE}/characters/{TARGET_CHARACTER_ID}/generate-video",
        json={"photo_id": "any-photo-id", "duration": 4},
        timeout=30,
    )
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    assert isinstance(data["detail"], list)


# module: photo ownership guard without real submit
def test_generate_video_rejects_non_member_photo_id(api_client):
    non_member_photo_id = str(uuid.uuid4())
    response = api_client.post(
        f"{API_BASE}/characters/{TARGET_CHARACTER_ID}/generate-video",
        json={"photo_id": non_member_photo_id, "duration": 3},
        timeout=30,
    )
    assert response.status_code == 404
    data = response.json()
    assert data["detail"] == "Foto selezionata non trovata"


# module: removed legacy endpoint validation
def test_character_export_endpoint_is_removed(api_client):
    response = api_client.get(f"{API_BASE}/characters/{TARGET_CHARACTER_ID}/export", timeout=30)
    assert response.status_code == 404


# module: source archive endpoint validation
def test_source_code_endpoint_returns_valid_zip_without_private_env(api_client):
    response = api_client.get(f"{API_BASE}/source-code", timeout=60)
    assert response.status_code == 200
    assert response.headers.get("content-type", "").startswith("application/zip")

    blob = io.BytesIO(response.content)
    with zipfile.ZipFile(blob) as archive:
        names = archive.namelist()
        assert len(names) > 0
        assert "backend/.env" not in names
        assert "frontend/.env" not in names
        assert not any(name.endswith("/.env") for name in names)
        assert not any(name.endswith(".env") for name in names)
