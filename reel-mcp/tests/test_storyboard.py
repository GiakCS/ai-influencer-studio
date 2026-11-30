"""Reel a scene (storyboard) e foto parlante. SadTalker è sostituito da un finto progetto
con la stessa interfaccia, così si verifica il collegamento senza scaricare 3,5 GB di modelli."""

import shutil
import sys

import pytest

from conftest import ff, richiede_ffmpeg
from reel import montaggio, parlato, pipeline
from reel.errori import ReelError


@richiede_ffmpeg
def test_storyboard_durate_testi_e_schermata_finale(cfg, media_finti):
    scene = [
        {"media": str(media_finti["video"])},  # video senza "secondi": tutta la sua durata (2 s)
        {"media": str(media_finti["foto_orizzontale"]), "secondi": 1.5, "testo": "Some people collect things."},
        {"media": str(media_finti["foto_verticale"]), "secondi": 2, "testo": "I collect beautiful little moments."},
    ]
    r = pipeline.crea_reel_storyboard(
        cfg, scene, nome="intro", voce_file=str(media_finti["audio"]),
        schermata_finale={"titolo": "Camilla", "sottotitolo": "little moments", "secondi": 1.5}, firma="AI character",
    )
    info = montaggio.info(cfg.cartella_output / "intro.mp4", cfg)
    assert (info["video"]["larghezza"], info["video"]["altezza"]) == (1080, 1920)
    assert abs(info["durata_s"] - 7.0) < 0.15  # 2 + 1,5 + 2 + 1,5
    assert [s["da_s"] for s in r["scene"]] == [0.0, 2.0, 3.5, 5.5]
    assert r["scene"][-1]["media"] == "schermata finale"
    testi = (cfg.cartella_lavoro / "sb_intro" / "testi.ass").read_text(encoding="utf-8")
    assert "0:00:02.00,0:00:03.50,Testo" in testi


@richiede_ffmpeg
def test_storyboard_senza_voce_ha_traccia_audio_muta(cfg, media_finti):
    r = pipeline.crea_reel_storyboard(cfg, [{"media": str(media_finti["foto_verticale"]), "secondi": 1}], nome="muto",
                                      firma="")
    assert montaggio.info(cfg.cartella_output / "muto.mp4", cfg)["audio"]["codec"] == "aac"
    assert r["durata_s"] == 1.0


def test_storyboard_scena_senza_media(cfg):
    with pytest.raises(ReelError, match="scena 1"):
        pipeline.crea_reel_storyboard(cfg, [{"secondi": 2}])


def test_sadtalker_non_configurato(cfg, monkeypatch, media_finti):
    monkeypatch.delenv("SADTALKER_DIR", raising=False)
    with pytest.raises(ReelError, match="SADTALKER_DIR"):
        parlato.anima_foto(media_finti["foto_verticale"], media_finti["audio"], cfg.cartella_output / "x.mp4", cfg)


@richiede_ffmpeg
def test_foto_parlante_con_sadtalker_finto(cfg, monkeypatch, media_finti, tmp_path):
    finto = tmp_path / "SadTalker"
    (finto / "src").mkdir(parents=True)
    (finto / "src" / "__init__.py").write_text("")
    # Stessa firma della classe vera: test(...) restituisce il percorso dell'MP4 generato.
    (finto / "src" / "gradio_demo.py").write_text(
        "import shutil, os\n"
        "class SadTalker:\n"
        "    def __init__(self, ckpt, cfg): pass\n"
        "    def test(self, img, audio, result_dir, still_mode, **kw):\n"
        f"        out = os.path.join(result_dir, 'r.mp4'); shutil.copy({str(media_finti['video'])!r}, out)\n"
        "        assert still_mode is True\n"
        "        return out\n"
    )
    monkeypatch.setenv("SADTALKER_DIR", str(finto))
    monkeypatch.setenv("SADTALKER_PYTHON", sys.executable)
    assert parlato.sadtalker_disponibile() == "pronto"
    out = parlato.anima_foto(media_finti["foto_verticale"], media_finti["audio"], cfg.cartella_output / "p.mp4", cfg)
    assert abs(montaggio.durata(out, cfg) - 2.0) < 0.1
