"""Client HeyGen con l'API simulata: verifica endpoint, header, corpo JSON e polling,
senza rete e senza consumare crediti."""

import pytest

from reel import heygen
from reel.errori import ReelError


class R:
    def __init__(self, status=200, json=None, headers=None, contenuto=b"mp4"):
        self.status_code, self._json, self.headers, self._c = status, json or {}, headers or {}, contenuto
        self.ok = status < 400
        self.text = str(json)

    def json(self):
        return self._json

    def iter_content(self, n):
        yield self._c

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class SessioneFinta:
    def __init__(self, stati):
        self.headers, self.chiamate, self.stati = {}, [], list(stati)

    def post(self, url, files=None, json=None, headers=None, timeout=None):
        self.chiamate.append(("POST", url, json, headers))
        if url.endswith("/v3/assets"):
            return R(json={"data": {"asset_id": f"asset_{files['file'][0]}"}})
        return R(json={"data": {"video_id": "vid1", "status": "waiting"}})

    def get(self, url, timeout=None):
        self.chiamate.append(("GET", url, None, None))
        return self.stati.pop(0)


@pytest.fixture
def finto(monkeypatch, tmp_path):
    foto, audio = tmp_path / "camilla.png", tmp_path / "voce.mp3"
    foto.write_bytes(b"png")
    audio.write_bytes(b"mp3")

    def prepara(stati):
        sess = SessioneFinta(stati)
        monkeypatch.setattr(heygen, "_sessione", lambda k: sess)
        monkeypatch.setattr(heygen.requests, "get", lambda url, stream, timeout: R(contenuto=b"video-finale"))
        return sess

    return foto, audio, prepara


def test_flusso_completo(finto, tmp_path):
    foto, audio, prepara = finto
    sess = prepara([R(json={"data": {"status": "processing"}}),
                    R(status=429, headers={"Retry-After": "3"}),
                    R(json={"data": {"status": "completed", "video_url": "https://x/v.mp4"}})])
    attese = []
    out = heygen.anima_foto(foto, audio, tmp_path / "out.mp4", motion_prompt="gentle smile",
                            api_key="K", attendi=attese.append)
    assert out.read_bytes() == b"video-finale"
    crea = [c for c in sess.chiamate if c[1].endswith("/v3/videos")][0]
    corpo = crea[2]
    assert corpo["type"] == "image" and corpo["aspect_ratio"] == "9:16"
    assert corpo["image"] == {"type": "asset_id", "asset_id": "asset_camilla.png"}
    assert corpo["audio_asset_id"] == "asset_voce.mp3"
    assert corpo["motion_prompt"] == "gentle smile"
    assert "Idempotency-Key" in crea[3]
    assert attese == [10, 3]  # un poll normale, poi il Retry-After del 429


def test_video_fallito(finto, tmp_path):
    foto, audio, prepara = finto
    prepara([R(json={"data": {"status": "failed", "failure_message": "no face"}})])
    with pytest.raises(ReelError, match="no face"):
        heygen.anima_foto(foto, audio, tmp_path / "o.mp4", api_key="K", attendi=lambda s: None)


def test_senza_chiave(monkeypatch, tmp_path):
    monkeypatch.delenv("HEYGEN_API_KEY", raising=False)
    with pytest.raises(ReelError, match="HEYGEN_API_KEY"):
        heygen.anima_foto(tmp_path / "a.png", tmp_path / "b.mp3", tmp_path / "o.mp4")


def test_errore_401_leggibile():
    assert "HEYGEN_API_KEY" in str(heygen._errore(R(status=401, json={"error": {"message": "bad"}}), "x"))
