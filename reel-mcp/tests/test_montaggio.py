"""Test del montaggio con FFmpeg reale: si verifica il file prodotto con ffprobe."""

import pytest

from conftest import richiede_ffmpeg
from reel import montaggio
from reel.errori import ReelError
from reel.sottotitoli import Parola, raggruppa, scrivi_ass


def test_ripartisci_rispetta_la_durata_minima():
    assert montaggio.ripartisci(9.0, 3) == [3.0, 3.0, 3.0]
    assert len(montaggio.ripartisci(3.0, 10)) == 2  # 3 s / 1,5 s = al massimo 2 scene
    with pytest.raises(ReelError):
        montaggio.ripartisci(5.0, 0)


@richiede_ffmpeg
def test_reel_completo_9_16_con_durata_dall_audio(cfg, media_finti, tmp_path):
    ass = scrivi_ass(raggruppa([Parola("Ciao", 0.2, 0.8), Parola("Camilla", 1.0, 1.8)]), tmp_path / "s.ass")
    esito = montaggio.assembla(
        [media_finti["foto_orizzontale"], media_finti["video"], media_finti["foto_verticale"]],
        media_finti["audio"], cfg.cartella_output / "test.mp4", cfg,
        sottotitoli_ass=ass, musica=media_finti["musica"], firma="@camilla · AI character",
    )
    info = montaggio.info(esito.video, cfg)
    assert info["video"]["larghezza"] == 1080 and info["video"]["altezza"] == 1920
    assert info["video"]["codec"] == "h264" and info["video"]["fps"] == "30/1"
    assert info["audio"]["codec"] == "aac"
    # audio di 4 s + 0,4 s di coda
    assert abs(info["durata_s"] - 4.4) < 0.15
    assert esito.segmenti == 2  # 4,4 s / 1,5 s -> al massimo 2 scene su 3 media


@richiede_ffmpeg
def test_percorsi_con_spazi_e_apostrofi(cfg, media_finti, tmp_path):
    cartella = tmp_path / "Camilla's foto" / "con spazi"
    cartella.mkdir(parents=True)
    foto = cartella / "l'aperitivo.jpg"
    foto.write_bytes(media_finti["foto_orizzontale"].read_bytes())
    ass = scrivi_ass(raggruppa([Parola("ok", 0, 1)]), cartella / "sub titoli.ass")
    esito = montaggio.assembla([foto], media_finti["audio"], cfg.cartella_output / "spazi.mp4", cfg, sottotitoli_ass=ass)
    assert esito.video.is_file()


@richiede_ffmpeg
def test_file_mancante_errore_chiaro(cfg, media_finti, tmp_path):
    with pytest.raises(ReelError, match="File non trovato"):
        montaggio.assembla([tmp_path / "nessuna.jpg"], media_finti["audio"], tmp_path / "x.mp4", cfg)


@richiede_ffmpeg
def test_errore_ffmpeg_riportato_con_il_log(cfg, tmp_path):
    finto = tmp_path / "rotto.mp4"
    finto.write_text("non sono un video")
    with pytest.raises(ReelError, match="ffprobe"):
        montaggio.durata(finto, cfg)


def test_ffmpeg_non_installato(cfg):
    with pytest.raises(ReelError, match="winget install ffmpeg"):
        montaggio.esegui(["programma-che-non-esiste-123", "-version"])
