"""Test dei sottotitoli: logica pura, nessun FFmpeg né rete."""

from reel.sottotitoli import (
    Parola, _colore_ass, leggi_srt, parole_da_eventi, raggruppa, scrivi_ass, scrivi_firma_ass,
    scrivi_srt, stima_parole,
)


def test_eventi_edge_tts_convertiti_in_secondi():
    eventi = [
        {"type": "WordBoundary", "offset": 1_000_000, "duration": 4_125_000, "text": "Ciao"},
        {"type": "SentenceBoundary", "offset": 0, "duration": 0, "text": "ignorato"},
    ]
    assert parole_da_eventi(eventi) == [Parola("Ciao", 0.1, 0.5125)]


def test_raggruppa_al_massimo_tre_parole():
    parole = [Parola(f"p{i}", i * 0.3, i * 0.3 + 0.25) for i in range(7)]
    blocchi = raggruppa(parole)
    assert [b.testo for b in blocchi] == ["p0 p1 p2", "p3 p4 p5", "p6"]


def test_raggruppa_spezza_sulle_pause():
    parole = [Parola("Ciao", 0.0, 0.3), Parola("Camilla", 1.2, 1.6)]
    assert [b.testo for b in raggruppa(parole)] == ["Ciao", "Camilla"]


def test_raggruppa_spezza_sulla_punteggiatura_e_sui_caratteri():
    # "Ciao," chiude il blocco per la virgola; "bellissimo meraviglioso" (23 caratteri)
    # supererebbe il limite di 22, quindi ogni parola lunga va in un blocco a sé.
    parole = [Parola("Ciao,", 0, 0.2), Parola("bellissimo", 0.2, 0.5), Parola("meraviglioso", 0.5, 0.9),
              Parola("un", 0.9, 1.0), Parola("po'", 1.0, 1.2)]
    assert [b.testo for b in raggruppa(parole)] == ["Ciao,", "bellissimo", "meraviglioso un po'"]


def test_blocchi_contigui_senza_lampeggio():
    parole = [Parola(f"p{i}", i * 0.3, i * 0.3 + 0.2) for i in range(6)]
    a, b = raggruppa(parole)
    assert a.fine == b.inizio


def test_stima_parole_copre_tutta_la_durata():
    parole = stima_parole("uno due tre", 3.0)
    assert len(parole) == 3
    assert parole[0].inizio == 0 and abs(parole[-1].fine - 3.0) < 1e-9
    assert stima_parole("", 3.0) == []


def test_srt_formato_e_rilettura(tmp_path):
    blocchi = raggruppa([Parola("Ciao", 0.1, 0.5), Parola("mondo", 3661.25, 3662.0)])
    srt = scrivi_srt(blocchi, tmp_path / "x.srt")
    testo = srt.read_text(encoding="utf-8")
    assert "00:00:00,100 --> " in testo
    assert "01:01:01,250 --> 01:01:02,000" in testo
    assert leggi_srt(srt) == blocchi


def test_ass_stile_e_testo_neutralizzato(tmp_path):
    blocchi = raggruppa([Parola("{ciao}", 0, 1)])
    ass = scrivi_ass(blocchi, tmp_path / "x.ass", colore="#FFD400", posizione="centro", maiuscolo=True)
    testo = ass.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in testo and "PlayResY: 1920" in testo
    assert "&H0000D4FF" in testo  # colore convertito in ordine BGR
    assert ",5,80,80,0,1" in testo  # allineamento centro, margine verticale 0
    assert "(CIAO)" in testo and "{" not in testo.split("[Events]")[1]


def test_colore_non_valido_diventa_bianco():
    assert _colore_ass("rosso") == "&H00FFFFFF"


def test_firma_dura_tutto_il_video(tmp_path):
    testo = scrivi_firma_ass("@camilla · AI character", 12.5, tmp_path / "f.ass").read_text(encoding="utf-8")
    assert "0:00:00.00,0:00:12.50,Firma" in testo
    assert "@camilla · AI character" in testo
