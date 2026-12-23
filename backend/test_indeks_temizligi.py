"""İndeks temizliği, sözcük ayırma ve arama ölçümü testleri."""
import json
import pickle
import re
from pathlib import Path

import pytest

from evaluation.arama_olcumu import cevap_var_mi, ilk_isabet
from indeks_temizligi import (
    kullanilacak_parcalar,
    okunamaz_mi,
    proje_belgesi_mi,
    sozcuklere_ayir,
    turkce_kucult,
)


def test_turkce_kucult_i_harflerini_korur():
    assert turkce_kucult("KIŞ DÖNEMİ") == "kış dönemi"


def test_sozcuklerde_noktalama_ve_ek_etkisi_azalir():
    assert sozcuklere_ayir("Öğrencinin, STAJI?") == ["öğren", "stajı"]
    assert sozcuklere_ayir("öğrenciler")[0] == sozcuklere_ayir("Öğrencinin")[0]


@pytest.mark.parametrize(
    "metin, beklenen",
    [
        ("", True),
        ("\ufffd\ufffd a \ufffd", True),
        ("0000614338 00000 n 0000614414 00000 n 0000614490 00000 n", True),
        ("Yaz okulu kayıtları 1 Temmuz'da başlar.", False),
    ],
)
def test_okunamaz_metin(metin, beklenen):
    assert okunamaz_mi(metin) is beklenen


def test_proje_raporu_ayrilir_universite_belgesi_kalir():
    assert proje_belgesi_mi({"filename": "Selcuk_AI_Asistan_Raporu.pdf"})
    assert proje_belgesi_mi(
        {"filename": "BİRİNCİ YAPAY ZEKA DESTEKLİ ÜNİVERSİTE BİLGİ ASİSTANI.pdf"}
    )
    assert not proje_belgesi_mi({"filename": "Bitirme_Arastirma_Projeleri_Yazim_Esaslari.pdf"})
    assert not proje_belgesi_mi({"filename": "selcuk.edu.tr_0a307b704f.txt"})


def test_tekrar_ve_okunamayan_parcalar_sayilir():
    kalan, rapor = kullanilacak_parcalar(
        ["Staj 40 gün", "STAJ  40 GÜN", "\ufffd\ufffd", "Rapor", "Harç"],
        [{}, {}, {}, {"filename": "DIŞ KAPAK.pdf"}, {}],
    )
    assert kalan == [0, 4]
    assert (rapor.okunamayan, rapor.proje_belgesi, rapor.tekrar, rapor.kalan) == (1, 1, 1, 2)


def test_ilk_isabet_sirasi():
    sonuclar = [{"content": "Harç"}, {"content": "AGNO  EN AZ 2.00 olmalı"}]
    assert ilk_isabet(r"agno en az 2\.00", sonuclar) == 2
    assert ilk_isabet("yok", sonuclar) == 0
    assert cevap_var_mi("minimum gpa", "MINIMUM GPA")


def test_soru_kumesi_gecerli():
    yol = Path(__file__).parent / "evaluation" / "arama_sorulari.json"
    sorular = json.loads(yol.read_text(encoding="utf-8"))
    assert len(sorular) == len({s["soru"] for s in sorular}) == 40
    for soru in sorular:
        re.compile(soru["beklenen"])


def test_hazir_indeks_vektor_ve_metinleri_birlikte_ayiklar(tmp_path, monkeypatch):
    faiss = pytest.importorskip("faiss")
    np = pytest.importorskip("numpy")
    pytest.importorskip("rank_bm25")
    import rag_service_improved as modul

    monkeypatch.setattr(modul, "SENTENCE_TRANSFORMERS_AVAILABLE", False)
    indeks = faiss.IndexFlatIP(3)
    indeks.add(np.eye(3, dtype="float32"))
    faiss.write_index(indeks, str(tmp_path / "i.faiss"))
    veri = {"documents": ["Staj süresi", "\ufffd\ufffd", "Harç ücreti"], "metadata": [{}, {}, {}]}
    (tmp_path / "m.pkl").write_bytes(pickle.dumps(veri))

    servis = modul.ImprovedRAGService(tmp_path / "rag")
    rapor = servis.hazir_indeksi_yukle(tmp_path / "i.faiss", tmp_path / "m.pkl")

    assert rapor.kalan == servis.faiss_index.ntotal == 2
    assert servis.documents == ["Staj süresi", "Harç ücreti"]
    assert servis.faiss_index.reconstruct(1).tolist() == [0.0, 0.0, 1.0]

    veri["metadata"].pop()
    (tmp_path / "m.pkl").write_bytes(pickle.dumps(veri))
    with pytest.raises(ValueError):
        servis.hazir_indeksi_yukle(tmp_path / "i.faiss", tmp_path / "m.pkl")
