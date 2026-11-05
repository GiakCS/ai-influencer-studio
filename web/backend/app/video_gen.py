"""Image-to-video generation on the fal.ai queue (Kling), called directly with FAL_KEY.

Runs synchronously: the server calls generate_video() in a worker thread.
Transient network errors and 429/5xx answers are retried; the submit request is
retried only when it certainly did not reach the provider, so a video is never
paid for twice.
"""
import base64
import io
import logging
import time
from typing import Any, Callable
from urllib.parse import urlparse

import requests

from .config import settings

logger = logging.getLogger(__name__)

QUEUE_ORIGIN = "https://queue.fal.run"
MAX_VIDEO_BYTES = 80 * 1024 * 1024
MAX_SOURCE_SIDE = 1920
GENERATION_TIMEOUT_S = 15 * 60
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
SUBMIT_RETRYABLE_STATUS = {429, 503}
MAX_ATTEMPTS = 5
MAX_POLL_ERRORS = 8

VIDEO_PROMPT = (
    "Turn this exact photo into a short vertical video that looks filmed on a smartphone, "
    "like an Instagram story. Preserve the same person, face, body, outfit and setting. "
    "Subtle natural motion: blinking, breathing, a small smile or head movement, hair and "
    "fabric moving slightly. Light handheld phone movement, no cinematic camera moves, no "
    "zoom, no cuts. Realistic, safe-for-work."
)
SEXY_VIDEO_PROMPT = (
    "Turn this exact photo into a short vertical video that looks filmed on a smartphone, "
    "like an Instagram story. Preserve the same person, face, body, outfit and setting. "
    "Sensual, flirtatious motion: she looks into the lens with a seductive gaze, slowly runs a "
    "hand through her hair, bites her lip or gives a teasing smile, sways her hips or shifts her "
    "pose slowly and confidently, leaning slightly toward the camera. Light handheld phone movement, "
    "no cinematic camera moves, no zoom, no cuts. The outfit stays on and in place: no nudity, "
    "nothing sexually explicit."
)
VIDEO_PROMPTS = {"standard": VIDEO_PROMPT, "sexy": SEXY_VIDEO_PROMPT}
NEGATIVE_PROMPT = (
    "blur, distortion, morphing, face changes, identity changes, extra limbs, warped hands, "
    "flicker, low quality, cartoon, text, watermark"
)

# Status labels stored on the character for the UI
STATUS_SUBMITTING = "submitting"
STATUS_QUEUED = "queued"
STATUS_PROCESSING = "processing"
STATUS_DOWNLOADING = "downloading"


class VideoGenerationError(Exception):
    pass


class InsufficientCreditsError(VideoGenerationError):
    pass


def _config() -> str:
    if not settings.fal_key:
        raise VideoGenerationError("Chiave FAL_KEY non configurata sul server")
    return settings.fal_key


def _headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Key {key}", "Content-Type": "application/json"}


def _trusted_queue_url(value: Any) -> str:
    """Only follow status/result URLs on fal's own queue host (the key is sent to them)."""
    if not isinstance(value, str):
        raise VideoGenerationError("Il servizio video ha restituito una risposta non valida")
    candidate = urlparse(value)
    allowed = urlparse(QUEUE_ORIGIN)
    if (
        candidate.scheme != allowed.scheme
        or candidate.netloc != allowed.netloc
        or candidate.username is not None
        or candidate.password is not None
        or candidate.fragment
        or not candidate.path.startswith("/")
    ):
        raise VideoGenerationError("Il servizio video ha restituito un indirizzo non valido")
    return value


def _error_detail(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, list) and detail:
        detail = detail[0].get("msg") if isinstance(detail[0], dict) else detail[0]
    return str(detail)[:160] if detail else ""


def _raise_for_status(response: requests.Response) -> None:
    code = response.status_code
    if code < 400:
        return
    if code == 402:
        raise InsufficientCreditsError("Credito insufficiente per generare il video")
    if code in (401, 403):
        raise VideoGenerationError("Chiave del servizio video non valida o non autorizzata")
    if code == 422:
        detail = _error_detail(response)
        raise VideoGenerationError(
            "Il servizio video ha rifiutato la richiesta" + (f": {detail}" if detail else "")
        )
    if code == 429:
        raise VideoGenerationError("Servizio video sovraccarico, riprova tra qualche minuto")
    raise VideoGenerationError(f"Errore del servizio video (HTTP {code})")


def _backoff(attempt: int, deadline: float) -> None:
    pause = min(2 ** attempt, 20, max(deadline - time.monotonic(), 0))
    time.sleep(pause)


def _get_with_retry(session: requests.Session, url: str, headers: dict, deadline: float, timeout: int):
    """GET that retries connection problems and 429/5xx answers until the deadline."""
    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            response = session.get(url, headers=headers, timeout=(10, min(timeout, remaining)))
        except requests.RequestException as exc:
            last_error = exc
        else:
            if response.status_code not in RETRYABLE_STATUS:
                _raise_for_status(response)
                return response
            last_error = VideoGenerationError(f"HTTP {response.status_code}")
        logger.warning("GET %s non riuscita (%s), nuovo tentativo", urlparse(url).path, last_error)
        _backoff(attempt, deadline)
    if time.monotonic() >= deadline:
        raise VideoGenerationError("Tempo massimo di generazione video superato")
    raise VideoGenerationError("Connessione al servizio video non riuscita") from last_error


def _submit(session: requests.Session, url: str, headers: dict, payload: dict) -> dict:
    """POST the job. Retried only when the request surely was not processed."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = session.post(url, headers=headers, json=payload, timeout=(10, 90))
        except requests.ConnectionError as exc:
            # Includes ConnectTimeout: the request never reached the provider
            if attempt == MAX_ATTEMPTS - 1:
                raise VideoGenerationError("Connessione al servizio video non riuscita") from exc
            logger.warning("Invio video non riuscito (%s), nuovo tentativo", exc)
        except requests.Timeout as exc:
            # A read timeout means the job may already be queued: do not resubmit
            raise VideoGenerationError(
                "Il servizio video non ha risposto in tempo; controlla la galleria prima di riprovare"
            ) from exc
        else:
            if response.status_code in SUBMIT_RETRYABLE_STATUS and attempt < MAX_ATTEMPTS - 1:
                logger.warning("Invio video: HTTP %s, nuovo tentativo", response.status_code)
            else:
                _raise_for_status(response)
                try:
                    return response.json()
                except ValueError as exc:
                    raise VideoGenerationError("Risposta non valida dal servizio video") from exc
        time.sleep(2 ** (attempt + 1))
    raise VideoGenerationError("Connessione al servizio video non riuscita")


def _download_video(session: requests.Session, url: Any, deadline: float) -> tuple[bytes, str]:
    if not isinstance(url, str):
        raise VideoGenerationError("Nessun video ricevuto dal servizio")
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise VideoGenerationError("Indirizzo del video generato non valido")
    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            with session.get(url, stream=True, timeout=(20, 120)) as response:
                if response.status_code in RETRYABLE_STATUS:
                    raise requests.HTTPError(f"HTTP {response.status_code}")
                if response.status_code >= 400:
                    raise VideoGenerationError(
                        f"Download del video non riuscito (HTTP {response.status_code})"
                    )
                mime = response.headers.get("content-type", "video/mp4").split(";")[0].strip()
                if not mime.startswith("video/"):
                    mime = "video/mp4"
                content = bytearray()
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    content.extend(chunk)
                    if len(content) > MAX_VIDEO_BYTES:
                        raise VideoGenerationError("Il video generato supera il limite di 80 MB")
            if not content:
                raise VideoGenerationError("Il servizio non ha restituito alcun video")
            return bytes(content), mime
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Download video non riuscito (%s), nuovo tentativo", exc)
            _backoff(attempt, max(deadline, time.monotonic() + 60))
    raise VideoGenerationError("Download del video non riuscito") from last_error


def prepare_source_image(raw: bytes) -> tuple[str, str]:
    """Validate the photo and shrink it to a base64 JPEG suitable for the upload."""
    if not raw:
        raise VideoGenerationError("La foto selezionata è vuota")
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(raw))
        image = image.convert("RGB")
        image.thumbnail((MAX_SOURCE_SIDE, MAX_SOURCE_SIDE))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=92)
    except Exception as exc:
        raise VideoGenerationError("La foto selezionata non è un'immagine leggibile") from exc
    return base64.b64encode(buffer.getvalue()).decode("ascii"), "image/jpeg"


def generate_video(
    image: bytes,
    duration: int,
    on_status: Callable[[str], None] | None = None,
    style: str = "standard",
) -> tuple[bytes, str]:
    if duration not in (3, 5):
        raise VideoGenerationError("La durata deve essere di 3 o 5 secondi")
    if style not in VIDEO_PROMPTS:
        raise VideoGenerationError("Stile video non valido")
    key = _config()
    image_b64, mime = prepare_source_image(image)

    def report(status: str) -> None:
        if on_status:
            try:
                on_status(status)
            except Exception:  # status reporting must never break the generation
                logger.exception("Aggiornamento stato video non riuscito")

    payload: dict[str, Any] = {
        "start_image_url": f"data:{mime};base64,{image_b64}",
        "duration": str(duration),
        "generate_audio": False,
        "shot_type": "customize",
        "cfg_scale": 0.5,
        "negative_prompt": NEGATIVE_PROMPT,
        "prompt": VIDEO_PROMPTS[style],
    }
    deadline = time.monotonic() + GENERATION_TIMEOUT_S
    with requests.Session() as session:
        report(STATUS_SUBMITTING)
        submission = _submit(session, f"{QUEUE_ORIGIN}/{settings.fal_video_model}", _headers(key), payload)
        status_url = _trusted_queue_url(submission.get("status_url"))
        result_url = _trusted_queue_url(submission.get("response_url"))
        logger.info("Video accodato: %s", submission.get("request_id", "?"))
        report(STATUS_QUEUED)

        poll_errors = 0
        pause = 2.0
        while time.monotonic() < deadline:
            try:
                status_response = _get_with_retry(session, status_url, _headers(key), deadline, 30)
                status_body = status_response.json()
            except ValueError:
                status_body = {}
                poll_errors += 1
            except VideoGenerationError:
                if time.monotonic() >= deadline:
                    raise
                poll_errors += 1
                if poll_errors >= MAX_POLL_ERRORS:
                    raise
                status_body = {}
            status = str(status_body.get("status") or "").upper()
            if status in {"COMPLETED", "OK"}:
                if status_body.get("error"):
                    raise VideoGenerationError(f"Generazione video non riuscita: {status_body['error']}"[:240])
                report(STATUS_DOWNLOADING)
                result_response = _get_with_retry(session, result_url, _headers(key), deadline, 60)
                try:
                    result = result_response.json()
                except ValueError as exc:
                    raise VideoGenerationError("Risposta non valida dal servizio video") from exc
                result = result.get("data", result) if isinstance(result, dict) else {}
                video = result.get("video") or {}
                return _download_video(session, video.get("url"), deadline)
            if status in {"FAILED", "CANCELLED", "CANCELED", "ERROR"}:
                raise VideoGenerationError(f"Generazione video non riuscita: {status}")
            if status == "IN_PROGRESS":
                report(STATUS_PROCESSING)
            time.sleep(min(pause, max(deadline - time.monotonic(), 0)))
            pause = min(pause * 1.5, 8.0)
    raise VideoGenerationError("Tempo massimo di generazione video superato")
