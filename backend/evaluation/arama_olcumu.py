"""Belge aramasının doğru parçayı bulma oranını ölçer.

Her soru için, cevabı içeren parçaların deseni arama_sorulari.json içinde
durur. İlk k sonuçtan en az biri desene uyarsa soru bulunmuş sayılır. Dil
modeli çalıştırılmaz; yalnız arama ölçülür.

Kullanım (backend klasöründe): python evaluation/arama_olcumu.py
"""
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from indeks_temizligi import turkce_kucult  # noqa: E402


def cevap_var_mi(desen: str, metin: str) -> bool:
    """Desen metinde Türkçe ya da İngilizce küçük harfle geçiyor mu?"""
    duz = re.sub(r"\s+", " ", metin)
    return bool(
        re.search(desen, turkce_kucult(duz))
        or re.search(desen, duz.replace("İ", "i").lower())
    )


def ilk_isabet(desen: str, sonuclar: Sequence[Dict[str, Any]]) -> int:
    """Cevabı içeren ilk sonucun sırası (1'den başlar), yoksa 0."""
    for sira, sonuc in enumerate(sonuclar, 1):
        if cevap_var_mi(desen, sonuc["content"]):
            return sira
    return 0


def main() -> int:
    """Soruları çalıştırıp bulunan ve bulunamayanları yazar."""
    from rag_service_improved import ImprovedRAGService

    veri = BACKEND / "data" / "rag"
    servis = ImprovedRAGService(veri)
    servis.hazir_indeksi_yukle(veri / "index_labse.faiss", veri / "metadata_labse.pkl")
    sorular: List[Dict[str, str]] = json.loads(
        (Path(__file__).parent / "arama_sorulari.json").read_text(encoding="utf-8")
    )

    siralar = []
    for kayit in sorular:
        sira = ilk_isabet(kayit["beklenen"], servis.hybrid_search(kayit["soru"], top_k=5))
        siralar.append(sira)
        print(f"{sira or '-'}  {kayit['soru']}")
    for k in (1, 3, 5):
        bulunan = sum(1 for s in siralar if 0 < s <= k)
        print(f"İlk {k} sonuçta: {bulunan}/{len(sorular)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
