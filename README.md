# econllm — BIST 100 için yerel çalışan, araç kullanan finansal analiz asistanı

CSE-481 Engineering Economics dönem projesi (Akdeniz Üniversitesi). Eğitim ve araştırma amaçlıdır; aracı kuruma bağlanmaz,
emir göndermez, yatırım tavsiyesi vermez.

**Temel ilke:** Dil modeli yorumlar ve açıklar. Python araçları hesaplar. Harness denetler. Geçmiş testi doğrular. Model yerelde çalışır.

## Ne yapar?

Türkçe bir soruyu alır (ör. "ASELS'te alt Bollinger bandına kaç kez dokunuldu?"), ince ayarlı yerel model doğru hesap aracını
doğru parametrelerle çağırır, araçlar sabitlenmiş veri üzerinde hesap yapar, harness kanıtları derler ve model yalnızca bu
kanıtlara dayanarak izinli eylem kümesinden bir analitik durum ile açıklama üretir. Her adım iz kaydına yazılır.

| Katman | Yer | Açıklama |
|---|---|---|
| Veri | `data/`, `src/econllm/veri/` | Fiyat (Yahoo Finance), bilanço (İş Yatırım), KAP açıklama zamanları, makro (TCMB, TÜİK, Fed). 10.09.2026'da dondurulmuş |
| Göstergeler | `src/econllm/gostergeler/` | SMA, EMA, KAMA, RSI, MACD, Bollinger, ATR, Supertrend, Ichimoku |
| Araçlar (15) | `src/econllm/araclar/` | Ödev dokümanı bölüm 22'deki araçlar; deterministik |
| MCP | `src/econllm/mcp_sunucu/` | Araçları Model Context Protocol (stdio) ile yayınlayan sunucu ve istemci |
| Harness | `src/econllm/harness/` | Durum makinesi, araç izinleri, kanıt paketi, risk kapısı, yanıt denetimi, iz kaydı, bellek |
| RAG | `rag/`, `src/econllm/rag/` | Tanım ve yöntem notları; yerel BM25 arama |
| Model | `src/econllm/model/` | Yerel llama.cpp ve Ollama istemcileri, istemler, sohbet şablonu |
| İnce ayar | `finetune/`, `src/econllm/egitim/` | Eğitim verisi üreticisi, LoRA ayarları, adaptör, değerlendirme |

## Kurulum

Gerekenler: Python 3.11+, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) (yalnızca temel model dosyasını
indirmek için) ve [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server` programı).

```bash
uv sync
brew install llama.cpp                 # llama-server (macOS; diğer sistemlerde llama.cpp kurulum belgesine bakın)
ollama pull qwen3:4b-instruct          # temel model (Qwen3-4B-Instruct-2507, GGUF Q4_K_M)
uv run python scripts/model_kur.py     # adaptörü doğrular (SHA-256) ve config/yerel_model.json'u yazar
```

İnce ayarlı model, `llama-server` üzerinde "temel GGUF + ayrı LoRA adaptörü" olarak çalışır (kurulu Ollama sürümü ayrı adaptör
dosyası yükleyemediği için). Model adı `econllm` adaptörü açar, `temel` aynı dosyayı adaptörsüz çalıştırır. Sunucu ilk soruda
kendiliğinden başlar.

**GitHub deposundan kuranlar için / If you cloned this from GitHub:** GitHub tek dosyada 100 MB sınırı koyduğu için model
eki dosyaları depoda değil, deponun "Releases" sayfasındaki `v1.0` sürümüne eklidir. `adapter_model.safetensors` (132 MB)
ve `econllm_lora.gguf` dosyalarını indirip `finetune/adapter/` klasörüne koyun, sonra `scripts/model_kur.py` betiğini
çalıştırın (betik adaptörün SHA-256 özetini `finetune/egitim_kaydi.json` içindeki değerle karşılaştırır). Teams'e yüklenen teslim dosyasında bu
dosyalar yerindedir. / The adapter weights exceed GitHub's 100 MB file limit; download both files from release `v1.0`
into `finetune/adapter/` and run `scripts/model_kur.py`.

Veri depoda sabitlenmiş olarak gelir; yeniden indirmek gerekmez. (Veriyi baştan kurmak için: `uv run python scripts/veri_indir.py`.)
Çalışma sırasında internet gerekmez; model yalnızca `127.0.0.1:8091` üzerindeki `llama-server` ile konuşur (`--offline`).

## Kullanım

```bash
# Tek soru (araçlar MCP üzerinden çağrılır; iz kaydı traces/ altına yazılır)
uv run python scripts/soru_sor.py --model econllm "THYAO'da 2024-2025 döneminde Pazartesi düşüş, Cuma yükseliş örüntüsü var mı?"

# Sonda insan incelemesi (KABUL / DEGISTIR / RED) sormak için
uv run python scripts/soru_sor.py --model econllm --incele "..."

# Beş örnek senaryo + tekrarlanabilirlik (her soru 3 kez)
uv run python scripts/senaryolari_calistir.py --model econllm --tekrar 3

# Sunum arayüzü: geçmiş soru-cevap kayıtları + canlı soru (tarayıcıda http://127.0.0.1:8765 açılır)
uv run python scripts/arayuz.py

# Bir aracı modelsiz, elle çağırmak
uv run python scripts/arac_cagir.py rank_sector_relative_strength '{"sector": "perakende", "horizon": 20}'

# Testler
uv run pytest -q
```

### Sunum arayüzü

`scripts/arayuz.py` yalnız bu bilgisayardan (127.0.0.1) açılan, internet ve ek kurulum gerektirmeyen bir sayfa sunar
(Python standart kütüphanesi; dış yazı tipi ya da CDN yok).

- **Geçmiş:** beş hazır senaryo, canlı sorulan sorular, sınama soruları ve 42 soruluk test kayıtları.
- **Her kayıt için:** cevap ve dayandığı kanıtlar; kontrol sisteminin 17 adımı; çağrılan araçlar, parametreleri, tarih
  aralıkları ve çıktıları; denetim sonuçları; model ve sürümü, sistem ve kullanıcı istemi, zaman damgaları, sıcaklık,
  seed, model çağrısı başına süre ve token sayıları.
- **Yeni soru:** `soru_sor.py` ile aynı model ve aynı kontrol sisteminden geçer; adımlar canlı izlenir, kayıt
  `traces/canli/` altına yazılır. Arayüzde soruya özel hiçbir kural ya da hazır cevap yoktur
  (`src/econllm/arayuz/calistirici.py`).

Görünümün renk, köşe ve gölge ölçüleri [Beautiful UI](https://www.beautifului.dev)'dan (MIT, © 2026 Shane Levine)
uyarlanmıştır; bileşenler bu proje için düz HTML/CSS olarak yeniden yazılmıştır, oradan kod ya da dosya yüklenmez.

## Harness akışı

`START → SELECT_UNIVERSE → LOAD_MARKET_DATA → CHECK_DATA_QUALITY → CALCULATE_TECHNICALS → RUN_SECTOR_RELATIVE_ANALYSIS →
RUN_PATTERN_AND_REVERSAL_ANALYSIS → LOAD_FUNDAMENTALS → LOAD_MACRO_CONTEXT → LOAD_NEWS_AND_SPEECH_CONTEXT → BUILD_EVIDENCE →
PREVIEW_STRATEGIES → RUN_BACKTEST → RISK_GATE → GENERATE_EXPLANATION → HUMAN_REVIEW → LOG_AND_CLOSE`

Model üç aşamada araç seçer; her aşamada yalnızca o aşamanın araçlarını görür:

1. **Veri ve kalite** — `check_data_quality` zorunludur; sert engel (HARD_BLOCK) çıkarsa analiz durur.
2. **Analiz** — senaryo araçları; durum sırası yalnızca ileri gider.
3. **Geçmiş testi** — `run_backtest`; aday (…_CANDIDATE) etiketleri geçmiş testi olmadan verilemez.

Sonra harness kanıt paketini derler, risk kapısı izinli eylemleri belirler, model JSON şemasıyla sınırlı bir yanıt üretir ve
yanıt denetlenir: araç çıktısında olmayan sayı, izinsiz eylem, kanıtsız sonuç, yatırım tavsiyesi ve kesim sonrası tarih
reddedilir. Denetimden geçen yanıt üretilemezse sonuç `ANALYSIS_UNSAFE` olur; uydurma yanıt sunulmaz.

## İnce ayar

- Temel model: `Qwen/Qwen3-4B-Instruct-2507` (Apache-2.0).
- Veri: `uv run python scripts/egitim_verisi_uret.py` → `finetune/train.jsonl`, `valid.jsonl`. Örnekler, gerçek harness'in
  deterministik bir "betik öğretmen" ile çalıştırılmasıyla üretilir; her sayı gerçek araç çıktısından gelir.
- Eğitim: `notebooks/egitim_colab.ipynb` (Google Colab, QLoRA). Ayarlar: `finetune/ayarlar.json`. Kayıt: `finetune/egitim_kaydi.json`.
- Değerlendirme: `uv run python scripts/degerlendir.py --model <ad> --etiket <etiket>` → `reports/degerlendirme_<etiket>.json`.
- Sınama için ayrılan hisseler (eğitimde odak olarak hiç kullanılmaz): THYAO, ASELS, TUPRS, EREGL, MAVI, BIMAS, MGROS, GARAN, FROTO, TCELL.

## Teslim

`uv run python scripts/paketle.py` → `submission.json` (dosya listesi, SHA-256 özetleri, temel model ve adaptör bilgisi).
`uv run python scripts/teslim_zip.py` → `teslim/econllm_teslim.zip` (teslim edilen tek dosya).

İki eğitim yapıldı; teslim edilen model ikincisidir (2012 örnek, 2 tur). İlk eğitimin (1000 örnek, 1 tur) ölçümleri
karşılaştırma için `_hizli1000` ekli dosyalarda durur (`reports/`, `traces/`, `finetune/egitim_kaydi_hizli1000.json`).

## Belgeler

- `reports/report.md` — teknik rapor (İngilizce)
- `reports/arastirma_0*.md` — dört senaryo ve makro araştırma raporları (`scripts/arastirma_raporlari.py` ile üretilir)
- `docs/veri_sozlugu.md` — veri sözlüğü
- `rag/bilgi_tabani.json` — bilgi tabanı belgeleri ve kaynak üst verileri
