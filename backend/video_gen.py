"""Image-to-video generation on the fal.ai queue (Kling) through the Emergent proxy.

Runs synchronously: the server calls generate_video() in a worker thread.
Transient network errors and 429/5xx answers are retried; the submit request is
retried only when it certainly did not reach the provider, so a video is never
paid for twice.
"""
import base64
import io
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger(__name__)

MODEL_ID = "fal-ai/kling-video/v3/standard/image-to-video"
QUEUE_ORIGIN = "https://queue.fal.run"
DEFAULT_PROXY_URL = "https://integrations.emergentagent.com"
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


def _config() -> tuple[str, str]:
    key = os.environ.get("EMERGENT_LLM_KEY")
    if not key:
        raise VideoGenerationError("Chiave EMERGENT_LLM_KEY non configurata sul server")
    proxy = (os.environ.get("INTEGRATION_PROXY_URL") or DEFAULT_PROXY_URL).rstrip("/")
    return key, f"{proxy}/api/v1/fal"


def _headers(key: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    job_id = os.environ.get("job_id")
    if job_id:
        headers.update({"X-App-ID": job_id, "X-Job-ID": job_id})
    run_id = os.environ.get("run_id")
    if run_id:
        headers["X-Environment-ID"] = run_id
    if extra:
        headers.update(extra)
    return headers


def _trusted_queue_url(value: Any, control_base: str) -> str:
    if not isinstance(value, str):
        raise VideoGenerationError("Il servizio video ha restituito una risposta non valida")
    candidate = urlparse(value)
    allowed = urlparse(f"{control_base}/queue")
    if (
        candidate.scheme != allowed.scheme
        or candidate.netloc != allowed.netloc
        or candidate.username is not None
        or candidate.password is not None
        or candidate.fragment
        or not candidate.path.startswith(allowed.path.rstrip("/") + "/")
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


def prepare_source_image(image_b64: str, mime: str) -> tuple[str, str]:
    """Validate the photo and shrink it to a JPEG suitable for the upload."""
    try:
        raw = base64.b64decode(image_b64, validate=True)
    except ValueError as exc:
        raise VideoGenerationError("La foto selezionata non è valida") from exc
    if not raw:
        raise VideoGenerationError("La foto selezionata è vuota")
    try:
        from PIL import Image
    except ImportError:
        return image_b64, mime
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
    image_b64: str,
    mime: str,
    duration: int,
    on_status: Callable[[str], None] | None = None,
) -> tuple[bytes, str]:
    if duration not in (3, 5):
        raise VideoGenerationError("La durata deve essere di 3 o 5 secondi")
    key, control_base = _config()
    image_b64, mime = prepare_source_image(image_b64, mime)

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
        "prompt": VIDEO_PROMPT,
    }
    deadline = time.monotonic() + GENERATION_TIMEOUT_S
    with requests.Session() as session:
        report(STATUS_SUBMITTING)
        submission = _submit(
            session,
            f"{control_base}/proxy",
            _headers(key, {"X-Fal-Target-Url": f"{QUEUE_ORIGIN}/{MODEL_ID}"}),
            payload,
        )
        status_url = _trusted_queue_url(submission.get("status_url"), control_base)
        result_url = _trusted_queue_url(submission.get("response_url"), control_base)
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
