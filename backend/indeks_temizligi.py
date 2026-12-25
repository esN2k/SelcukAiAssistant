"""Arama indeksinin yüklenirken temizlenmesi ve Türkçe sözcük ayırma.

Hazır indekste PDF'lerin çözülmeden metin sanılmış baytları, aynı menü
metninin tekrarları ve projenin kendi raporları da duruyor. Bunlar arama
sonuçlarında gerçek sayfaların yerini alıyor. Vektör dosyasını yeniden
üretmeden, yükleme sırasında ayıklanırlar.
"""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Set, Tuple

# Kaynak değil, projenin kendi yazdığı metinler (dosya adında aranır).
PROJE_BELGELERI = re.compile(
    r"yapay zeka destekl[iı]|selcuk[_-]a[iı]|selçuk (üniversitesi )?a[iı]|"
    r"^dış kapak|^eks[iı]k_ver[iı]",
)

_SOZCUK = re.compile(r"\w+")
_BOSLUK = re.compile(r"\s+")
_PDF_XREF = re.compile(r"\d{10} \d{5} [nf]\b")
_TARAMA_BILGISI = re.compile(
    r"SOURCE_URL:\s*\S+\s*|TITLE:\s*|SCRAPED_AT:\s*\S+\s*|CONTENT_HASH:\s*\S+\s*"
)
_LIRA_SIMGESI = re.compile(r"₺\s*(\d[\d.,]*)")
_KOK_UZUNLUGU = 5


@dataclass
class TemizlikRaporu:
    """Ayıklanan parçaların sayısı."""

    toplam: int = 0
    okunamayan: int = 0
    proje_belgesi: int = 0
    tekrar: int = 0

    @property
    def kalan(self) -> int:
        """Aramada kullanılacak parça sayısı."""
        return self.toplam - self.okunamayan - self.proje_belgesi - self.tekrar


def turkce_kucult(metin: str) -> str:
    """İ/i ve I/ı eşlemesini koruyarak küçük harfe çevirir."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def sozcuklere_ayir(metin: str) -> List[str]:
    """BM25 için noktalamasız sözcükler üretir.

    Türkçe ekler sona geldiği için her sözcüğün ilk beş harfi alınır;
    "stajı" ile "stajın" böylece aynı köke yaklaşır.
    """
    return [s[:_KOK_UZUNLUGU] for s in _SOZCUK.findall(turkce_kucult(metin))]


def parca_metni(metin: str) -> str:
    """Tarayıcının sayfa başına yazdığı adres, tarih ve özet satırlarını atar.

    Özet (CONTENT_HASH) rastgele rakamlar, tarih ise belgeyle ilgisiz bir yıl
    taşır; ikisi de sıralayıcıya ve modele gereksiz sayı olarak gider. Lira
    simgesi de açılır, çünkü Turkcell modeli onu "Rupi" diye okuyor.
    """
    metin = _TARAMA_BILGISI.sub("", metin).strip()
    return _LIRA_SIMGESI.sub(r"\1 TL", metin)


def okunamaz_mi(metin: str) -> bool:
    """Metnin çözülememiş PDF içeriği olup olmadığını söyler."""
    if not metin.strip():
        return True
    if metin.count("\ufffd") / len(metin) > 0.02:
        return True
    return len(_PDF_XREF.findall(metin)) >= 3


def proje_belgesi_mi(metadata: Dict[str, Any]) -> bool:
    """Parçanın projenin kendi raporundan gelip gelmediğini söyler."""
    ad = str(metadata.get("filename", ""))
    return bool(PROJE_BELGELERI.search(turkce_kucult(ad)))


def kullanilacak_parcalar(
    documents: List[str], metadata: List[Dict[str, Any]]
) -> Tuple[List[int], TemizlikRaporu]:
    """Aramada tutulacak parçaların sıra numaralarını döndürür."""
    rapor = TemizlikRaporu(toplam=len(documents))
    gorulen: Set[str] = set()
    kalan: List[int] = []
    for sira, (metin, bilgi) in enumerate(zip(documents, metadata)):
        if okunamaz_mi(metin):
            rapor.okunamayan += 1
            continue
        if proje_belgesi_mi(bilgi):
            rapor.proje_belgesi += 1
            continue
        anahtar = _BOSLUK.sub(" ", turkce_kucult(metin)).strip()
        if anahtar in gorulen:
            rapor.tekrar += 1
            continue
        gorulen.add(anahtar)
        kalan.append(sira)
    return kalan, rapor
