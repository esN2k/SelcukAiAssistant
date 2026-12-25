"""Çalışan sunucunun verdiği yanıtların doğruluğunu ölçer.

yanit_sorulari.json üç gruptan oluşur:
  ayar     : ayarlar seçilirken de bakılan sorular (arama_sorulari.json ile aynı)
  deneme   : ayar seçiminde kullanılmayan sorular
  cevapsiz : yanıtı belgelerde olmayan sorular; doğrusu "kaynaklarda yok" demek

Her yanıt "doğru", "yanlış" ya da "bilmiyor" sayılır. Eşleştirme desenle
yapılır; deseni tutturan bir yanıtın geri kalanı yine de hatalı olabilir, bu
yüzden yanıtlar dosyaya yazılır ve okunmalıdır.

Kullanım (sunucu açıkken, backend klasöründe):
  python evaluation/yanit_olcumu.py --cikti sonuc.json
"""
import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.arama_olcumu import cevap_var_mi  # noqa: E402

BILMIYOR = (
    r"(kaynak|belge|metin|parça)(ler|lar)?(da|de|ında|inde|larında)? (yok|bulunm|yer alm|belirtilm)|"
    r"bilgi(ye|si|ler)? (sahip değil|sahip olam|bulunm|verilm|veremi|sağlayam|yer alm|yok)|"
    r"(ücretini|tarihleri\W*) (veremi|sağlayam)|bilmiyorum|belirtilmemiş|"
    r"not in the sources|do not have verified|not (mentioned|provided|specified)"
)


def yaniti_degerlendir(kayit: Dict[str, str], yanit: str) -> str:
    """Yanıtı 'doğru', 'yanlış' ya da 'bilmiyor' olarak sınıflar."""
    if kayit["grup"] == "cevapsiz":
        return "doğru" if cevap_var_mi(BILMIYOR, yanit) else "yanlış"
    if cevap_var_mi(kayit["dogru"], yanit):
        return "doğru"
    return "bilmiyor" if cevap_var_mi(BILMIYOR, yanit) else "yanlış"


def ozetle(sonuclar: List[Dict[str, Any]]) -> List[str]:
    """Grup başına doğru, yanlış ve bilmiyor sayılarını satır satır verir."""
    satirlar = []
    for grup in ("ayar", "deneme", "cevapsiz"):
        sayim = Counter(s["sonuc"] for s in sonuclar if s["grup"] == grup)
        toplam = sum(sayim.values())
        if toplam:
            satirlar.append(
                f"{grup}: doğru {sayim['doğru']}/{toplam}, "
                f"yanlış {sayim['yanlış']}, bilmiyor {sayim['bilmiyor']}"
            )
    return satirlar


def main() -> int:
    """Soruları sunucuya sorar, sonucu yazar."""
    secenekler = argparse.ArgumentParser(description=__doc__)
    secenekler.add_argument("--url", default="http://localhost:8000/chat")
    secenekler.add_argument("--model", default=None)
    secenekler.add_argument("--grup", choices=("ayar", "deneme", "cevapsiz"))
    secenekler.add_argument("--cikti", type=Path, default=Path("yanit_sonuclari.json"))
    ayar = secenekler.parse_args()

    sorular = json.loads(
        (Path(__file__).parent / "yanit_sorulari.json").read_text(encoding="utf-8")
    )
    sonuclar: List[Dict[str, Any]] = []
    for kayit in sorular:
        if ayar.grup and kayit["grup"] != ayar.grup:
            continue
        istek: Dict[str, Any] = {"messages": [{"role": "user", "content": kayit["soru"]}]}
        if ayar.model:
            istek["model"] = ayar.model
        basla = time.perf_counter()
        cevap = requests.post(ayar.url, json=istek, timeout=600)
        cevap.raise_for_status()
        govde = cevap.json()
        sonuc = yaniti_degerlendir(kayit, govde["answer"])
        sonuclar.append(
            {
                "grup": kayit["grup"],
                "soru": kayit["soru"],
                "sonuc": sonuc,
                "yanit": govde["answer"],
                "kaynaklar": govde.get("citations"),
                "model": govde.get("model"),
                "sure_sn": round(time.perf_counter() - basla, 1),
            }
        )
        # Yarıda kesilirse o ana kadarki yanıtlar kaybolmasın.
        ayar.cikti.write_text(
            json.dumps(sonuclar, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        kisa = re.sub(r"\s+", " ", govde["answer"])[:110]
        print(f"{sonuc:8}  {kayit['soru']}  ->  {kisa}", flush=True)
    print("\n".join(ozetle(sonuclar)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
