import io
from unittest.mock import MagicMock, patch

import pytest

from app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_index_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Speech to Text" in res.data


def test_transcribe_no_file(client):
    res = client.post("/transcribe")
    assert res.status_code == 400
    data = res.get_json()
    assert data["success"] is False


def test_transcribe_invalid_extension(client):
    data = {"file": (io.BytesIO(b"hello"), "test.txt")}
    res = client.post("/transcribe", data=data, content_type="multipart/form-data")
    assert res.status_code == 400
    data = res.get_json()
    assert data["success"] is False
    assert "not supported" in data["error"]


@patch("app.client")
def test_transcribe_success(mock_openai):
    mock_result = MagicMock()
    mock_result.text = "Hello world"
    mock_result.language = "english"
    mock_openai.audio.transcriptions.create.return_value = mock_result

    app.config["TESTING"] = True
    with app.test_client() as c:
        data = {"file": (io.BytesIO(b"\x00" * 100), "audio.mp3")}
        res = c.post("/transcribe", data=data, content_type="multipart/form-data")

    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert body["text"] == "Hello world"
    assert body["language"] == "english"


@patch("app.client")
def test_transcribe_api_error(mock_openai):
    mock_openai.audio.transcriptions.create.side_effect = Exception("API error")

    app.config["TESTING"] = True
    with app.test_client() as c:
        data = {"file": (io.BytesIO(b"\x00" * 100), "audio.wav")}
        res = c.post("/transcribe", data=data, content_type="multipart/form-data")

    assert res.status_code == 500
    body = res.get_json()
    assert body["success"] is False
    assert "API error" in body["error"]
