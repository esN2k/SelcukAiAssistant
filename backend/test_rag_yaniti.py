"""Belgeye dayalı yanıtın kurulması ve denetlenmesi için birim testleri."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import main
from config import Config
from evaluation.yanit_olcumu import ozetle, yaniti_degerlendir
from indeks_temizligi import parca_metni
from ollama_service import OllamaService
from providers.base import ChatResult
from providers.ollama_provider import OllamaProvider
from rag_guard_improved import ImprovedRAGGuard
from rag_yaniti import belgede_olmayanlar, kaynak_adi, rag_mesajlari, yaniti_denetle
from schemas import ChatMessage

DERGI = "SELÇUK BAKIŞ, 2004 yılından bu yana 3 aylık periyotta okurlarıyla buluşmaktadır."
UCRET = "DİŞİ KEDİ KISIRLAŞTIRMA 7,000.00 TL - 7,500.00 TL"


def test_belgede_olmayan_yil_yakalanir():
    assert belgede_olmayanlar("Dergi 2014 yılından beri çıkıyor.", [DERGI], "") == ["2014"]
    assert belgede_olmayanlar("Dergi 2004 yılından beri çıkıyor.", [DERGI], "") == []


@pytest.mark.parametrize("yazim", ["7.000 TL", "7,000.00 TL", "7000 TL", "7.500 TL"])
def test_binlik_ayirici_farki_hata_sayilmaz(yazim):
    assert belgede_olmayanlar(f"Ücret {yazim}.", [UCRET], "") == []


def test_liste_numarasi_ve_sorudaki_sayi_hata_sayilmaz():
    yanit = "10. Dilekçe\n11. Form\n2209 projesi için ikisi de gerekir."
    assert belgede_olmayanlar(yanit, ["Dilekçe ve form"], "2209 projesinde ne gerekir?") == []


def test_uydurma_adres_yakalanir():
    belge = "İletişim: ydyo@selcuk.edu.tr, https://ILTEK.selcuk.edu.tr"
    assert belgede_olmayanlar("ydyo@selcuk.edu.tr adresine yazın.", [belge], "") == []
    assert belgede_olmayanlar("Bakınız: https://iltek.selcuk.edu.tr.", [belge], "") == []
    assert belgede_olmayanlar("https://www.ornek.org/burs", [belge], "") == ["www.ornek.org/burs"]


def test_dayanaksiz_yanit_yerine_belge_gosterilir():
    yanit, kaynak = yaniti_denetle("2014 yılından beri.", [DERGI], "Ne zamandan beri?", "tr")
    assert "2014" not in yanit
    assert "2004 yılından bu yana" in yanit
    assert kaynak is True


def test_kaynaklarda_yok_yaniti_tek_bicime_getirilir():
    yanit, kaynak = yaniti_denetle("Bu bilgi kaynaklarda yok. Ama 1999 olabilir.", [DERGI], "?", "tr")
    assert yanit == main.rag_no_source_message("tr")
    assert kaynak is False


def test_belgeler_son_soruya_eklenir_gecmis_korunur():
    gecmis = [
        ChatMessage(role="system", content="uzun genel istem"),
        ChatMessage(role="user", content="ilk soru"),
        ChatMessage(role="assistant", content="ilk yanıt"),
        ChatMessage(role="user", content="Dergi ne zamandan beri çıkıyor?"),
    ]
    mesajlar = rag_mesajlari(gecmis, [DERGI], "tr", True)
    assert [m.role for m in mesajlar] == ["system", "user", "assistant", "user"]
    assert "uzun genel istem" not in mesajlar[0].content
    assert DERGI in mesajlar[-1].content
    assert mesajlar[-1].content.endswith("Soru: Dergi ne zamandan beri çıkıyor?")


def test_uzun_belge_mesaj_sinirina_takilmaz():
    mesajlar = rag_mesajlari([ChatMessage(role="user", content="soru")], ["a" * 12000], "tr", True)
    assert len(mesajlar[-1].content) > 12000


def test_tarama_bilgisi_atilir_baslik_kalir():
    metin = (
        "SOURCE_URL: https://a.selcuk.edu.tr/\nTITLE: Dergi\n"
        "SCRAPED_AT: 2026-01-17T01:00:05.326517\nCONTENT_HASH: 4d8e2004cf\n\nAsıl metin"
    )
    assert parca_metni(metin) == "Dergi\nAsıl metin"


def test_lira_simgesi_acilir():
    assert parca_metni("| ₺18.919 | ₺ 4.730 |") == "| 18.919 TL | 4.730 TL |"


def test_windows_yolundan_dosya_adi():
    assert kaynak_adi({"source": "E:\\proje\\data\\a.txt"}) == "a.txt"
    assert kaynak_adi({"source": "/srv/data/b.md"}) == "b.md"


def test_ollama_secenekleri_rakam_bozan_cezayi_icermez():
    secenekler = OllamaService._secenekler(0.0, 0.9, 256)
    assert secenekler["repeat_penalty"] == Config.OLLAMA_REPEAT_PENALTY == 1.0
    assert secenekler["num_ctx"] == Config.MAX_CONTEXT_TOKENS


def test_kisa_yanit_selamlamaya_cevrilmez():
    assert OllamaService._clean_reasoning_artifacts("40 iş günü.") == "40 iş günü."


def test_siralayici_ilgisiz_adaylari_eler():
    guard = ImprovedRAGGuard.__new__(ImprovedRAGGuard)
    guard.reranker = MagicMock()
    guard.reranker.predict.return_value = [-3.0, 5.0, 1.0, -9.0]
    adaylar = [{"content": str(i), "metadata": {}} for i in range(4)]
    assert [c["content"] for c in guard.validate_and_rerank("soru", adaylar)] == ["1", "2"]
    guard.reranker.predict.return_value = [-5.0, -6.0]
    assert guard.validate_and_rerank("soru", adaylar[:2]) == []


@pytest.mark.parametrize("uc", ["/chat", "/chat/stream"])
@patch("main.appwrite_client", None)
def test_uclar_dayanaksiz_sayiyi_gostermez(uc):
    istek = {"messages": [{"role": "user", "content": "Selçuk Bakış dergisi ne zamandan beri çıkıyor?"}]}
    uret = AsyncMock(return_value=ChatResult(text="2014 yılından beri çıkıyor.", usage=None))
    with (
        patch.object(OllamaProvider, "generate", uret),
        patch("main._belgeleri_getir", return_value=([DERGI], ["dergi.txt"])),
        patch("main.cache_service.get_cached_response", return_value=None),
        patch("main.cache_service.set_cached_response"),
    ):
        yanit = TestClient(main.app).post(uc, json=istek)
    assert yanit.status_code == 200
    assert "2014" not in yanit.text
    assert "2004" in yanit.text
    assert "dergi.txt" in yanit.text
    assert uret.await_args.kwargs["temperature"] == 0.0


def test_olcum_siniflari():
    kayit = {"grup": "ayar", "dogru": r"\b2004\b"}
    assert yaniti_degerlendir(kayit, "2004 yılından beri.") == "doğru"
    assert yaniti_degerlendir(kayit, "2014 yılından beri.") == "yanlış"
    assert yaniti_degerlendir(kayit, "Bu bilgi kaynaklarda yok.") == "bilmiyor"
    assert yaniti_degerlendir({"grup": "cevapsiz"}, "Bu bilgi kaynaklarda yok.") == "doğru"
    assert yaniti_degerlendir({"grup": "cevapsiz"}, "Ücret 500 TL.") == "yanlış"
    assert ozetle([{"grup": "ayar", "sonuc": "doğru"}]) == ["ayar: doğru 1/1, yanlış 0, bilmiyor 0"]
