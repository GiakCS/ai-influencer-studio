import base64
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

MODEL_ID = "fal-ai/kling-video/v3/standard/image-to-video"
EMERGENT_LLM_KEY = os.environ["EMERGENT_LLM_KEY"]
INTEGRATION_PROXY_BASE = os.environ["INTEGRATION_PROXY_URL"].rstrip("/")
CONTROL_BASE = f"{INTEGRATION_PROXY_BASE}/api/v1/fal"
PUBLIC_QUEUE_BASE = f"{CONTROL_BASE}/queue"
QUEUE_ORIGIN = "https://queue.fal.run"
MAX_VIDEO_BYTES = 80 * 1024 * 1024


class VideoGenerationError(Exception):
    pass


class InsufficientCreditsError(VideoGenerationError):
    pass


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {EMERGENT_LLM_KEY}",
        "Content-Type": "application/json",
    }
    job_id = os.environ.get("job_id")
    if job_id:
        headers.update({"X-App-ID": job_id, "X-Job-ID": job_id})
    run_id = os.environ.get("run_id")
    if run_id:
        headers["X-Environment-ID"] = run_id
    if extra:
        headers.update(extra)
    return headers


def _trusted_queue_url(value: str) -> str:
    candidate = urlparse(value)
    allowed = urlparse(PUBLIC_QUEUE_BASE)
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


def _get_with_retry(url: str, deadline: float, timeout: int) -> requests.Response:
    delay = 1
    for attempt in range(5):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            return requests.get(url, headers=_headers(), timeout=min(timeout, remaining))
        except (requests.ConnectTimeout, requests.ReadTimeout, requests.ConnectionError) as exc:
            if attempt == 4:
                raise VideoGenerationError("Connessione al servizio video non riuscita") from exc
            time.sleep(min(delay, max(remaining, 0)))
            delay *= 2
    raise VideoGenerationError("Tempo massimo di generazione video superato")


def _download_video(url: str) -> tuple[bytes, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise VideoGenerationError("Indirizzo del video generato non valido")
    response = requests.get(url, stream=True, timeout=(20, 120))
    response.raise_for_status()
    content = bytearray()
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        content.extend(chunk)
        if len(content) > MAX_VIDEO_BYTES:
            raise VideoGenerationError("Il video generato supera il limite di 80 MB")
    if not content:
        raise VideoGenerationError("Il servizio non ha restituito alcun video")
    return bytes(content), response.headers.get("content-type", "video/mp4").split(";")[0]


def generate_video(image_b64: str, mime: str, duration: int) -> tuple[bytes, str]:
    if duration not in (3, 5):
        raise VideoGenerationError("La durata deve essere di 3 o 5 secondi")
    try:
        base64.b64decode(image_b64, validate=True)
    except ValueError as exc:
        raise VideoGenerationError("La foto selezionata non è valida") from exc

    payload: dict[str, Any] = {
        "start_image_url": f"data:{mime};base64,{image_b64}",
        "duration": str(duration),
        "generate_audio": False,
        "shot_type": "customize",
        "cfg_scale": 0.5,
        "negative_prompt": "blur, distortion, face changes, identity changes, low quality",
        "prompt": (
            "Create a polished social-media short video from this exact photo. Preserve the same "
            "person, face, body, outfit and setting. Add subtle natural blinking, breathing, gentle "
            "hair and fabric movement, and a slow cinematic camera push. Smooth realistic motion, SFW."
        ),
    }
    response = requests.post(
        f"{CONTROL_BASE}/proxy",
        headers=_headers({"X-Fal-Target-Url": f"{QUEUE_ORIGIN}/{MODEL_ID}"}),
        json=payload,
        timeout=60,
    )
    if response.status_code == 402:
        raise InsufficientCreditsError("Credito insufficiente per generare il video")
    response.raise_for_status()
    submission = response.json()
    status_url = _trusted_queue_url(submission["status_url"])
    result_url = _trusted_queue_url(submission["response_url"])
    deadline = time.monotonic() + 900

    while time.monotonic() < deadline:
        status_response = _get_with_retry(status_url, deadline, 30)
        status_response.raise_for_status()
        status_body = status_response.json()
        status = (status_body.get("status") or "").upper()
        if status in {"COMPLETED", "OK"}:
            if status_body.get("error"):
                raise VideoGenerationError(str(status_body["error"]))
            result_response = _get_with_retry(result_url, deadline, 60)
            result_response.raise_for_status()
            result = result_response.json()
            result = result.get("data", result)
            video = result.get("video") or {}
            video_url = video.get("url")
            if not video_url:
                raise VideoGenerationError("Nessun video ricevuto dal servizio")
            return _download_video(video_url)
        if status in {"FAILED", "CANCELLED", "CANCELED", "ERROR"}:
            raise VideoGenerationError(f"Generazione video non riuscita: {status}")
        time.sleep(2)
    raise VideoGenerationError("Tempo massimo di generazione video superato")