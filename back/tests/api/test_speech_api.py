"""Tests for UC-12 Speech/Voice endpoints, logging, and configuration."""
from __future__ import annotations

from io import BytesIO
import json
import logging
import wave

from fastapi.testclient import TestClient

from app.api.speech import VoiceProblem, rate_limiter
from app.config import settings
from app.logging import VoiceTraceEvent, write_voice_trace
from app.main import app


def _make_wav_bytes(
    *,
    channels: int = 1,
    sample_width: int = 2,
    sample_rate: int = 16_000,
    duration_seconds: float = 0.2,
) -> bytes:
    buf = BytesIO()
    frame_count = int(sample_rate * duration_seconds)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frame_count * channels)
    return buf.getvalue()


def test_voice_trace_event_logging_and_privacy(caplog):
    event = VoiceTraceEvent(
        request_id="11111111-1111-4111-8111-111111111111",
        operation="transcribe",
        locale="en",
        status_code=200,
        duration_ms=42,
        audio_bytes=3200,
    )
    with caplog.at_level(logging.INFO, logger="gem"):
        write_voice_trace(event)

    assert len(caplog.records) == 1
    msg = caplog.records[0].message
    assert msg.startswith("voice_trace ")
    payload = json.loads(msg.removeprefix("voice_trace "))
    assert payload["request_id"] == "11111111-1111-4111-8111-111111111111"
    assert payload["operation"] == "transcribe"
    assert payload["status_code"] == 200
    assert "transcript" not in payload
    assert "audio" not in payload


def test_speech_settings_defaults_and_routes_registered():
    assert settings.speech_models_dir == ".models"
    assert settings.speech_stt_model == "small"
    assert settings.speech_tts_ar_model == "facebook/mms-tts-ara"
    assert settings.speech_tts_voice_en == "en_US-lessac-medium"
    assert settings.speech_max_audio_bytes == 10_000_000
    assert settings.speech_max_audio_seconds == 30

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/voice/transcribe" in paths
    assert "/api/v1/voice/speak" in paths


def test_transcribe_success(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        "app.api.speech._provider_transcribe",
        lambda audio, audio_type, locale: ("Who was Khufu?", "en"),
    )
    wav = _make_wav_bytes()

    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("question.wav", wav, "audio/wav")},
        data={"locale": "auto"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["transcript"] == "Who was Khufu?"
    assert body["locale"] == "en"
    assert "request_id" in body


def test_transcribe_invalid_locale_returns_422(client: TestClient):
    wav = _make_wav_bytes()
    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("question.wav", wav, "audio/wav")},
        data={"locale": "fr"},
    )
    assert resp.status_code == 422


def test_transcribe_empty_audio_returns_400_or_422(client: TestClient):
    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("empty.wav", b"", "audio/wav")},
        data={"locale": "en"},
    )
    assert resp.status_code in (400, 422)


def test_transcribe_invalid_wav_returns_422(client: TestClient):
    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("bad.wav", b"not-a-wav-file", "audio/wav")},
        data={"locale": "en"},
    )
    assert resp.status_code == 422


def test_transcribe_oversized_audio_returns_413(client: TestClient, monkeypatch):
    monkeypatch.setattr("app.api.speech.settings.speech_max_audio_bytes", 100)
    wav = _make_wav_bytes(duration_seconds=0.1)
    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("big.wav", wav, "audio/wav")},
        data={"locale": "en"},
    )
    assert resp.status_code in (413, 422)


def test_transcribe_provider_failure_returns_503(client: TestClient, monkeypatch):

    def _fail(audio, audio_type, locale):
        raise VoiceProblem(503, "stt_unavailable", "Voice input is temporarily unavailable.")

    monkeypatch.setattr("app.api.speech._provider_transcribe", _fail)
    wav = _make_wav_bytes()
    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("q.wav", wav, "audio/wav")},
        data={"locale": "en"},
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "stt_unavailable"


def test_speak_english_and_arabic_success(client: TestClient, monkeypatch):
    wav = _make_wav_bytes()
    monkeypatch.setattr("app.api.speech._provider_speak", lambda text, locale: (wav, "audio/wav"))

    for loc in ("en", "ar"):
        resp = client.post(
            "/api/v1/voice/speak",
            json={
                "request_id": "22222222-2222-4222-8222-222222222222",
                "text": "Welcome to the Grand Egyptian Museum.",
                "locale": loc,
            },
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("audio/wav")
        assert resp.content == wav


def test_speak_invalid_request_returns_422(client: TestClient):
    resp = client.post(
        "/api/v1/voice/speak",
        json={
            "request_id": "22222222-2222-4222-8222-222222222222",
            "text": "",
            "locale": "fr",
        },
    )
    assert resp.status_code == 422


def test_speak_provider_failure_returns_503(client: TestClient, monkeypatch):

    def _fail(text, locale):
        raise VoiceProblem(503, "tts_unavailable", "Speech output is temporarily unavailable.")

    monkeypatch.setattr("app.api.speech._provider_speak", _fail)
    resp = client.post(
        "/api/v1/voice/speak",
        json={
            "request_id": "22222222-2222-4222-8222-222222222222",
            "text": "Hello",
            "locale": "en",
        },
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "tts_unavailable"
