"""
DOSYA ADI: api/error_messages.py
AMAÇ: Backend genelindeki Türkçe hata ve durum mesajlarını tek yerde toplamak.
NE YAPAR:
  - Hata sınıfları, model sağlayıcıları ve RAG servisi için metinleri tanımlar.
BAĞIMLILIKLAR:
  - yok
NOT: İlk sürüm depoya hiç eklenmemişti. Bu dosya 23.12.2026'da, onu kullanan
koda bakılarak yeniden yazıldı.
"""
from __future__ import annotations

# Genel hatalar
BEKLENMEYEN_HATA = "Beklenmeyen bir hata oluştu. Lütfen daha sonra tekrar deneyin."
DOGRULAMA_HATASI = "Gönderilen veri hatalı. Lütfen bilgileri kontrol edin."
BAGLANTI_HATASI = "Servise bağlanılamadı. Lütfen daha sonra tekrar deneyin."
ZAMAN_ASIMI = "İstek zaman aşımına uğradı. Lütfen tekrar deneyin."
SUNUCU_HATASI = "Sunucu hatası oluştu. Lütfen daha sonra tekrar deneyin."
KAYNAK_BULUNAMADI = "İstenen kaynak bulunamadı."
YETKISIZ = "Bu işlem için yetkiniz yok."
ERISIM_ENGELLENDI = "Bu kaynağa erişim izniniz yok."

# Sohbet ve model
MESAJ_LISTESI_BOS = "Mesaj listesi boş olamaz."
MODEL_SAGLAYICI_BULUNAMADI = "İstenen model sağlayıcısı bulunamadı."
MODEL_HATASI = "Model yanıt üretirken hata oluştu."

# Yönetim uçları
YONETIM_KAPALI = "Yönetim uçları kapalı. Açmak için ADMIN_TOKEN tanımlayın."
YONETIM_ANAHTARI_HATALI = "X-Admin-Token başlığı eksik ya da hatalı."

# Ollama
OLLAMA_API_HATA = "Ollama API hatası"
OLLAMA_YANIT_YOK = "Modelden yanıt alınamadı. Lütfen tekrar deneyin."
OLLAMA_ZAMAN_ASIMI = "Ollama yanıtı zaman aşımına uğradı."
OLLAMA_BAGLANTI = "Ollama servisine bağlanılamadı"
OLLAMA_BAGLANTI_BASARISIZ = "Ollama bağlantısı kurulamadı."
OLLAMA_GENEL = "Ollama isteği tamamlanamadı."
OLLAMA_ERISIM_YOK = "Ollama servisine erişilemiyor."
OLLAMA_MODEL_YUKLU_DEGIL = (
    "Model Ollama'da yüklü değil. Yüklemek için: ollama pull {model_id}"
)

# Hugging Face
HF_BAGIMLILIK_EKSIK = (
    "Hugging Face bağımlılıkları eksik: pip install -r requirements-hf.txt"
)
HF_MODEL_ONBELLEKTE_YOK = "Hugging Face modeli yerel önbellekte bulunamadı."
HF_CUDA_YOK = "CUDA bulunamadı, Hugging Face modeli CPU üzerinde çalışacak."
HF_MPS_YOK = "MPS bulunamadı, Hugging Face modeli CPU üzerinde çalışacak."
HF_4BIT_UYARI = "4 bit yükleme yalnızca CUDA ile çalışır, bu ayar yok sayıldı."

# Model kataloğu
SAGLAYICI_TANIMSIZ = "Model sağlayıcısı tanımlı değil."
API_ANAHTARI_EKSIK = "API anahtarı eksik: {keys}"

# RAG
RAG_DEVRE_DISI = "RAG devre dışı."
RAG_ETKIN_DEGIL = "RAG servisi etkin değil."
RAG_HAZIR_DEGIL = "RAG servisi hazır değil."
RAG_BASLATILAMADI = "RAG servisi başlatılamadı"
RAG_PATH_EKSIK = "RAG_VECTOR_DB_PATH tanımlı değil."
RAG_FAISS_EKSIK = "FAISS kurulu değil: pip install faiss-cpu"
RAG_CUDA_YOK = "CUDA bulunamadı, gömme modeli CPU üzerinde çalışacak."
RAG_MPS_YOK = "MPS bulunamadı, gömme modeli CPU üzerinde çalışacak."
RAG_GOMLEME_BOYUTU_ALINAMADI = "Gömme modelinin vektör boyutu alınamadı."
RAG_METADATA_OKUNAMADI = "RAG metadata dosyası okunamadı."
RAG_INDEKS_TUTARSIZ = (
    "RAG indeksi tutarsız: indekste {index_total}, metadata'da {meta_total} kayıt var."
)
