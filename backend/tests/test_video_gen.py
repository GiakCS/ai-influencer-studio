"""video_gen against a fake HTTP session: retries, errors and safety checks."""
import base64
import io
import sys
from pathlib import Path

import pytest
import requests

sys.path.append(str(Path(__file__).resolve().parents[1]))
import video_gen  # noqa: E402

PROXY = "https://proxy.test"
QUEUE = f"{PROXY}/api/v1/fal/queue/requests/abc"


def _png_b64():
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (10, 20, 30)).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


class FakeResponse:
    def __init__(self, status=200, body=None, content=b"", headers=None):
        self.status_code = status
        self._body = body
        self._content = content
        self.headers = headers or {}

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body

    def iter_content(self, chunk_size=1):
        yield self._content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSession:
    """Plays back scripted answers: each item is a FakeResponse or an exception."""

    def __init__(self, posts, gets):
        self.posts = list(posts)
        self.gets = list(gets)
        self.post_calls = 0
        self.get_calls = []

    def post(self, url, **kwargs):
        self.post_calls += 1
        item = self.posts.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def get(self, url, **kwargs):
        self.get_calls.append(url)
        item = self.gets.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("EMERGENT_LLM_KEY", "test-key")
    monkeypatch.setenv("INTEGRATION_PROXY_URL", PROXY)
    monkeypatch.setattr(video_gen.time, "sleep", lambda s: None)

    def install(posts, gets):
        session = FakeSession(posts, gets)
        monkeypatch.setattr(video_gen.requests, "Session", lambda: session)
        return session

    return install


SUBMITTED = FakeResponse(body={"status_url": f"{QUEUE}/status", "response_url": QUEUE, "request_id": "abc"})
VIDEO_OK = FakeResponse(content=b"mp4data", headers={"content-type": "video/mp4"})
RESULT_OK = FakeResponse(body={"video": {"url": "https://cdn.test/v.mp4"}})


def test_happy_path_survives_transient_errors_and_reports_status(fake):
    session = fake(
        [FakeResponse(503), SUBMITTED],
        [
            requests.ConnectionError("reset"),
            FakeResponse(502),
            FakeResponse(body={"status": "IN_QUEUE"}),
            FakeResponse(body={"status": "IN_PROGRESS"}),
            FakeResponse(body={"status": "COMPLETED"}),
            RESULT_OK,
            requests.ReadTimeout("slow cdn"),
            VIDEO_OK,
        ],
    )
    seen = []
    data, mime = video_gen.generate_video(_png_b64(), "image/png", 5, seen.append)
    assert (data, mime) == (b"mp4data", "video/mp4")
    assert session.post_calls == 2
    assert seen == ["submitting", "queued", "processing", "downloading"]


def test_insufficient_credits(fake):
    fake([FakeResponse(402)], [])
    with pytest.raises(video_gen.InsufficientCreditsError):
        video_gen.generate_video(_png_b64(), "image/png", 3)


def test_submit_read_timeout_is_not_resubmitted(fake):
    session = fake([requests.ReadTimeout("slow"), SUBMITTED], [])
    with pytest.raises(video_gen.VideoGenerationError, match="galleria"):
        video_gen.generate_video(_png_b64(), "image/png", 3)
    assert session.post_calls == 1


def test_untrusted_status_url_is_rejected(fake):
    fake([FakeResponse(body={"status_url": "https://evil.test/x", "response_url": QUEUE})], [])
    with pytest.raises(video_gen.VideoGenerationError, match="indirizzo non valido"):
        video_gen.generate_video(_png_b64(), "image/png", 3)


def test_provider_failure_is_reported(fake):
    fake([SUBMITTED], [FakeResponse(body={"status": "FAILED"})])
    with pytest.raises(video_gen.VideoGenerationError, match="FAILED"):
        video_gen.generate_video(_png_b64(), "image/png", 3)


def test_invalid_key_message(fake):
    fake([FakeResponse(401)], [])
    with pytest.raises(video_gen.VideoGenerationError, match="Chiave"):
        video_gen.generate_video(_png_b64(), "image/png", 3)


def test_invalid_inputs(fake):
    fake([], [])
    with pytest.raises(video_gen.VideoGenerationError, match="durata"):
        video_gen.generate_video(_png_b64(), "image/png", 4)
    with pytest.raises(video_gen.VideoGenerationError, match="non è valida"):
        video_gen.generate_video("%%%", "image/png", 3)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("EMERGENT_LLM_KEY", raising=False)
    with pytest.raises(video_gen.VideoGenerationError, match="EMERGENT_LLM_KEY"):
        video_gen.generate_video(_png_b64(), "image/png", 3)


def test_source_image_is_shrunk_to_jpeg():
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (4000, 3000)).save(buffer, format="PNG")
    b64, mime = video_gen.prepare_source_image(base64.b64encode(buffer.getvalue()).decode(), "image/png")
    image = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert mime == "image/jpeg" and max(image.size) == video_gen.MAX_SOURCE_SIDE
