"""Privacy-conscious speech endpoints for UC-12."""
from __future__ import annotations

import asyncio
from io import BytesIO
import logging
from pathlib import Path
import subprocess
import sys
from threading import Lock
import time
from email import policy
from email.parser import BytesParser
from typing import Literal
from uuid import UUID, uuid4
import wave

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from app.config import settings
from app.contracts.chat import ErrorBody, ErrorResponse
from app.logging import VoiceTraceEvent, write_voice_trace
from app.rate_limit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])
rate_limiter = SlidingWindowRateLimiter(limit=10, window_seconds=60)
logger = logging.getLogger("gem.voice")
_whisper_lock = Lock()
_piper_lock = Lock()
_whisper_model_instance = None
_piper_voice_instances: dict[str, object] = {}
_mms_model_instance = None
_mms_tokenizer_instance = None

LocaleHint = Literal["ar", "en", "auto"]


class TranscriptionResponse(BaseModel):
    request_id: UUID
    transcript: str
    locale: LocaleHint


class SpeakRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    text: str = Field(min_length=1, max_length=5000)
    locale: Literal["ar", "en"]


class VoiceProblem(Exception):
    def __init__(self, status_code: int, code: str, message: str, *, retry_after: int | None = None) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retry_after = retry_after


def _error_response(request_id: UUID, problem: VoiceProblem) -> JSONResponse:
    payload = ErrorResponse(
        request_id=request_id,
        error=ErrorBody(
            code=problem.code,
            message=problem.message,
            retry_after_seconds=problem.retry_after,
        ),
    ).model_dump(mode="json", exclude_none=True)
    return JSONResponse(
        status_code=problem.status_code,
        content=payload,
        headers={"Cache-Control": "no-store"},
    )


def _rate_limit_key(request: Request) -> str:
    forwarded_ip = request.headers.get("x-real-ip") if settings.app_env == "production" else None
    client_ip = forwarded_ip or (request.client.host if request.client else "unknown")
    return f"ip:{client_ip}"


def _voice_trace(
    *, request_id: UUID, operation: str, locale: str, status_code: int,
    duration_ms: int, error_code: str | None = None, audio_bytes: int | None = None,
    response_bytes: int | None = None,
) -> None:
    write_voice_trace(
        VoiceTraceEvent(
            request_id=str(request_id), operation=operation, locale=locale,
            status_code=status_code, error_code=error_code, duration_ms=duration_ms,
            audio_bytes=audio_bytes, response_bytes=response_bytes,
        )
    )


def _parse_multipart(content_type: str, body: bytes) -> tuple[bytes, str, str]:
    """Extract only `audio` and `locale` fields without persisting the request body."""
    try:
        header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
        form = BytesParser(policy=policy.default).parsebytes(header + body)
    except (UnicodeEncodeError, ValueError):
        raise VoiceProblem(422, "audio_rejected", "Send one audio recording and a supported language.") from None

    if not form.is_multipart():
        raise VoiceProblem(422, "audio_rejected", "Send the recording as multipart form data.")

    audio: bytes | None = None
    audio_type = ""
    locale = "auto"
    seen_fields: set[str] = set()
    for part in form.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        if name not in {"audio", "locale"} or name in seen_fields:
            raise VoiceProblem(422, "audio_rejected", "Send one audio recording and a supported language.")
        seen_fields.add(name)
        payload = part.get_payload(decode=True) or b""
        if name == "audio":
            audio = payload
            audio_type = part.get_content_type().lower()
        else:
            try:
                locale = payload.decode("utf-8").strip()
            except UnicodeDecodeError:
                raise VoiceProblem(422, "audio_rejected", "The selected language is not supported.") from None

    if audio is None or not audio or "locale" not in seen_fields:
        raise VoiceProblem(422, "audio_rejected", "Record one non-empty question before sending it.")
    if locale not in {"ar", "en", "auto"}:
        raise VoiceProblem(422, "audio_rejected", "The selected language is not supported.")
    if not (audio_type.startswith("audio/") or audio_type == "application/octet-stream"):
        raise VoiceProblem(422, "audio_rejected", "This audio format is not supported.")
    if len(audio) > settings.speech_max_audio_bytes:
        raise VoiceProblem(422, "audio_rejected", "The recording is too large. Please record a shorter question.")
    return audio, audio_type, locale  # caller drops these bytes as soon as transcription finishes


def _whisper_model():
    """Load the multilingual CPU model once and keep downloaded weights locally."""
    global _whisper_model_instance
    if _whisper_model_instance is None:
        from faster_whisper import WhisperModel

        model_dir = Path(settings.speech_models_dir)
        model_dir.mkdir(parents=True, exist_ok=True)
        _whisper_model_instance = WhisperModel(
            settings.speech_stt_model,
            device="cpu",
            compute_type="int8",
            download_root=str(model_dir / "whisper"),
        )
    return _whisper_model_instance


def _provider_transcribe(audio: bytes, audio_type: str, locale: str) -> tuple[str, str]:
    """Transcribe in memory with local multilingual Whisper weights."""
    if audio_type not in {"audio/wav", "audio/x-wav"}:
        raise VoiceProblem(422, "audio_rejected", "The recording format is not supported.")
    try:
        with wave.open(BytesIO(audio), "rb") as wav:
            sample_rate = wav.getframerate()
            channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            frame_count = wav.getnframes()
            if (
                wav.getcomptype() != "NONE"
                or sample_rate != 16_000
                or channels != 1
                or sample_width != 2
                or frame_count <= 0
                or frame_count > sample_rate * settings.speech_max_audio_seconds
            ):
                raise VoiceProblem(
                    422,
                    "audio_rejected",
                    f"Record one mono 16 kHz question of {settings.speech_max_audio_seconds} seconds or less.",
                )
            pcm_audio = wav.readframes(frame_count)
    except VoiceProblem:
        raise
    except (wave.Error, EOFError, OSError):
        raise VoiceProblem(422, "audio_rejected", "The recording is not a valid PCM WAV file.") from None

    try:
        import numpy as np

        samples = np.frombuffer(pcm_audio, dtype="<i2").astype(np.float32) / 32768.0
        with _whisper_lock:
            model = _whisper_model()
            segments, info = model.transcribe(
                samples,
                language={"ar": "ar", "en": "en"}.get(locale),
                beam_size=3,
                vad_filter=True,
            )
            transcript = "".join(segment.text for segment in segments).strip()
    except Exception:
        raise VoiceProblem(503, "stt_unavailable", "Voice input failed. You can type your question instead.") from None
    if not transcript:
        raise VoiceProblem(422, "audio_rejected", "No speech was detected. You can type your question instead.")
    if len(transcript) > settings.max_chat_message_length:
        raise VoiceProblem(422, "audio_rejected", "The transcript is too long. Please ask a shorter question or type it.")
    detected_locale = info.language
    if detected_locale.startswith("ar"):
        response_locale = "ar"
    elif detected_locale.startswith("en"):
        response_locale = "en"
    else:
        response_locale = locale if locale in {"ar", "en"} else "auto"
    return transcript, response_locale


def _provider_speak(text: str, locale: str) -> tuple[bytes, str]:
    """Synthesize the requested locale locally and return an in-memory WAV."""
    if locale == "ar":
        return _mms_speak(text)

    from piper import PiperVoice

    model_dir = Path(settings.speech_models_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    voice_name = settings.speech_tts_voice_en
    voice_path = model_dir / f"{voice_name}.onnx"
    try:
        with _piper_lock:
            if voice_name not in _piper_voice_instances:
                if not voice_path.is_file():
                    subprocess.run(
                        [sys.executable, "-m", "piper.download_voices", voice_name, "--data-dir", str(model_dir)],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        timeout=180,
                    )
                _piper_voice_instances[voice_name] = PiperVoice.load(str(voice_path))
            voice = _piper_voice_instances[voice_name]
            output = BytesIO()
            with wave.open(output, "wb") as wav_file:
                voice.synthesize_wav(text, wav_file)
            audio = output.getvalue()
    except Exception:
        raise VoiceProblem(503, "tts_unavailable", "Speech playback is unavailable. The text answer is still available.") from None
    if not audio:
        raise VoiceProblem(503, "tts_unavailable", "Speech playback is unavailable. The text answer is still available.")
    if len(audio) > settings.speech_max_audio_bytes:
        raise VoiceProblem(503, "tts_unavailable", "Speech playback is unavailable. The text answer is still available.")
    return audio, "audio/wav"


def _mms_speak(text: str) -> tuple[bytes, str]:
    """Synthesize Arabic locally with the Arabic MMS-TTS VITS checkpoint."""
    global _mms_model_instance, _mms_tokenizer_instance
    try:
        import numpy as np
        import torch
        from transformers import AutoTokenizer, VitsModel

        model_dir = Path(settings.speech_models_dir)
        model_dir.mkdir(parents=True, exist_ok=True)
        cache_dir = str(model_dir / "huggingface")
        with _piper_lock:
            if _mms_model_instance is None or _mms_tokenizer_instance is None:
                _mms_tokenizer_instance = AutoTokenizer.from_pretrained(
                    settings.speech_tts_ar_model, cache_dir=cache_dir
                )
                _mms_model_instance = VitsModel.from_pretrained(
                    settings.speech_tts_ar_model, cache_dir=cache_dir
                ).to("cpu")
            inputs = _mms_tokenizer_instance(text, return_tensors="pt")
            with torch.no_grad():
                waveform = _mms_model_instance(**inputs).waveform.squeeze().cpu().numpy()
            pcm = np.clip(waveform * 32767, -32768, 32767).astype("<i2").tobytes()
            output = BytesIO()
            with wave.open(output, "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(int(_mms_model_instance.config.sampling_rate))
                wav_file.writeframes(pcm)
            audio = output.getvalue()
    except Exception:
        raise VoiceProblem(503, "tts_unavailable", "Speech playback is unavailable. The text answer is still available.") from None
    if not audio or len(audio) > settings.speech_max_audio_bytes:
        raise VoiceProblem(503, "tts_unavailable", "Speech playback is unavailable. The text answer is still available.")
    return audio, "audio/wav"


async def _read_audio_form(request: Request) -> tuple[bytes, str, str]:
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data;"):
        raise VoiceProblem(422, "audio_rejected", "Send the recording as multipart form data.")

    max_form_bytes = settings.speech_max_audio_bytes + 64_000
    declared_length = request.headers.get("content-length")
    if declared_length and declared_length.isdigit() and int(declared_length) > max_form_bytes:
        raise VoiceProblem(422, "audio_rejected", "The recording is too large. Please record a shorter question.")

    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_form_bytes:
            raise VoiceProblem(422, "audio_rejected", "The recording is too large. Please record a shorter question.")
        chunks.append(chunk)
    body = b"".join(chunks)
    chunks.clear()
    try:
        return _parse_multipart(content_type, body)
    finally:
        body = b""


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    responses={
        422: {"description": "Audio rejected or invalid language."},
        429: {"description": "Voice request rate limit reached."},
        503: {"description": "Speech recognition unavailable; use typed input."},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["audio", "locale"],
                        "properties": {
                            "audio": {"type": "string", "format": "binary"},
                            "locale": {"type": "string", "enum": ["ar", "en", "auto"]},
                        },
                    }
                }
            },
        }
    },
)
async def transcribe(request: Request) -> JSONResponse:
    """Transcribe one question, then discard the audio without logging content."""
    request_id = uuid4()
    started_at = time.perf_counter()
    locale = "auto"
    audio_size: int | None = None
    status_code = 200
    error_code: str | None = None
    audio = b""
    try:
        retry_after = rate_limiter.check(_rate_limit_key(request))
        if retry_after is not None:
            raise VoiceProblem(429, "rate_limited", "Too many voice requests. Try again later.", retry_after=retry_after)
        audio, audio_type, locale = await _read_audio_form(request)
        audio_size = len(audio)
        transcript, detected_locale = await asyncio.to_thread(_provider_transcribe, audio, audio_type, locale)
        return JSONResponse(
            status_code=200,
            content=TranscriptionResponse(request_id=request_id, transcript=transcript, locale=detected_locale).model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )
    except VoiceProblem as problem:
        status_code = problem.status_code
        error_code = problem.code
        return _error_response(request_id, problem)
    except Exception:
        status_code = 503
        error_code = "stt_unavailable"
        logger.warning("voice_transcribe_failed request_id=%s", request_id)
        return _error_response(request_id, VoiceProblem(503, "stt_unavailable", "Voice input failed. You can type your question instead."))
    finally:
        audio = b""
        _voice_trace(
            request_id=request_id, operation="transcribe", locale=locale,
            status_code=status_code, error_code=error_code,
            duration_ms=max(0, int((time.perf_counter() - started_at) * 1000)), audio_bytes=audio_size,
        )


@router.post(
    "/speak",
    response_class=Response,
    responses={
        200: {"description": "Generated speech audio.", "content": {"audio/wav": {}}},
        422: {"description": "Invalid speech request."},
        429: {"description": "Voice request rate limit reached."},
        503: {"description": "Speech playback unavailable; text answer remains available."},
    },
)
async def speak(payload: SpeakRequest, request: Request) -> Response:
    """Generate optional speech for a visible answer, without logging its text."""
    status_code = 200
    started_at = time.perf_counter()
    error_code: str | None = None
    response_size: int | None = None
    try:
        retry_after = rate_limiter.check(_rate_limit_key(request))
        if retry_after is not None:
            raise VoiceProblem(429, "rate_limited", "Too many voice requests. Try again later.", retry_after=retry_after)
        audio, audio_type = await asyncio.to_thread(_provider_speak, payload.text, payload.locale)
        response_size = len(audio)
        return Response(
            content=audio,
            media_type=audio_type,
            headers={"X-Request-ID": str(payload.request_id), "Cache-Control": "no-store"},
        )
    except VoiceProblem as problem:
        status_code = problem.status_code
        error_code = problem.code
        return _error_response(payload.request_id, problem)
    except Exception:
        status_code = 503
        error_code = "tts_unavailable"
        logger.warning("voice_speak_failed request_id=%s", payload.request_id)
        return _error_response(
            payload.request_id,
            VoiceProblem(503, "tts_unavailable", "Speech playback is unavailable. The text answer is still available."),
        )
    finally:
        _voice_trace(
            request_id=payload.request_id, operation="speak", locale=payload.locale,
            status_code=status_code, error_code=error_code,
            duration_ms=max(0, int((time.perf_counter() - started_at) * 1000)), response_bytes=response_size,
        )
