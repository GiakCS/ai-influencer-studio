"""Test della raccolta media. Le API Pexels/Pixabay sono simulate: niente rete, niente chiavi."""

import pytest

from reel import media
from reel.errori import ReelError


class RispostaFinta:
    def __init__(self, json_data=None, status=200, contenuto=b"dati"):
        self._json, self.status_code, self._contenuto = json_data, status, contenuto
        self.ok = status < 400
        self.text = ""

    def json(self):
        return self._json

    def raise_for_status(self):
        if not self.ok:
            raise media.requests.HTTPError(str(self.status_code))

    def iter_content(self, chunk_size):
        yield self._contenuto

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def richieste(monkeypatch):
    """Registra le richieste e risponde con i dati preparati dal test."""
    stato = {"api": None, "chiamate": []}

    def get(url, params=None, headers=None, timeout=None, stream=False):
        stato["chiamate"].append({"url": url, "params": params, "headers": headers})
        if stream:
            return RispostaFinta(contenuto=b"file-" + url.encode())
        return stato["api"]

    monkeypatch.setattr(media.requests, "get", get)
    return stato


def test_pexels_senza_chiave_spiega_dove_crearla(tmp_path):
    with pytest.raises(ReelError, match="pexels.com/api"):
        media.cerca_pexels("rome", "video", 1, None, tmp_path)


def test_pexels_video_sceglie_variante_verticale_vicina_a_1920(richieste, tmp_path):
    richieste["api"] = RispostaFinta({"videos": [{
        "id": 7, "url": "https://pexels.com/v/7", "user": {"name": "Ana"},
        "video_files": [
            {"width": 2160, "height": 3840, "link": "https://x/4k.mp4"},
            {"width": 1080, "height": 1920, "link": "https://x/hd.mp4"},
            {"width": 1920, "height": 1080, "link": "https://x/orizz.mp4"},
        ],
    }]})
    trovati = media.cerca_pexels("rome street", "video", 1, "CHIAVE", tmp_path)
    assert richieste["chiamate"][0]["headers"] == {"Authorization": "CHIAVE"}
    assert richieste["chiamate"][0]["params"]["orientation"] == "portrait"
    assert richieste["chiamate"][1]["url"] == "https://x/hd.mp4"
    assert trovati[0].autore == "Ana" and trovati[0].tipo == "video"
    assert (tmp_path / "pexels_7_rome-street.mp4").read_bytes() == b"file-https://x/hd.mp4"


def test_pexels_chiave_rifiutata(richieste, tmp_path):
    richieste["api"] = RispostaFinta(status=401)
    with pytest.raises(ReelError, match="Chiave API rifiutata"):
        media.cerca_pexels("rome", "foto", 1, "SBAGLIATA", tmp_path)


def test_pixabay_scarta_i_video_orizzontali(richieste, tmp_path):
    richieste["api"] = RispostaFinta({"hits": [
        {"id": 1, "user": "a", "pageURL": "p1", "videos": {"large": {"url": "https://x/o.mp4", "width": 1920, "height": 1080}}},
        {"id": 2, "user": "b", "pageURL": "p2", "videos": {"large": {"url": "https://x/v.mp4", "width": 1080, "height": 1920}}},
    ]})
    trovati = media.cerca_pixabay("flowers", "video", 3, "K", tmp_path)
    assert [m.autore for m in trovati] == ["b"]


def test_download_gia_presente_non_viene_ripetuto(richieste, tmp_path):
    dest = tmp_path / "gia.mp4"
    dest.write_bytes(b"vecchio")
    media._scarica("https://x/nuovo.mp4", dest)
    assert dest.read_bytes() == b"vecchio" and richieste["chiamate"] == []


def test_elenca_locali_con_filtro_e_tipo(tmp_path):
    for nome in ["Camilla serra.jpg", "Piscina1.JPG", "clip serra.mp4", "note.txt", ".nascosto.jpg"]:
        (tmp_path / nome).write_bytes(b"x")
    nomi = lambda lst: [m.percorso.split("/")[-1].split("\\")[-1] for m in lst]  # noqa: E731
    assert nomi(media.elenca_locali(tmp_path)) == ["Camilla serra.jpg", "Piscina1.JPG", "clip serra.mp4"]
    assert nomi(media.elenca_locali(tmp_path, "SERRA", "foto")) == ["Camilla serra.jpg"]
    assert nomi(media.elenca_locali(tmp_path, "piscina serra", "video")) == ["clip serra.mp4"]


def test_elenca_locali_cartella_inesistente(tmp_path):
    with pytest.raises(ReelError, match="non esiste"):
        media.elenca_locali(tmp_path / "manca")
