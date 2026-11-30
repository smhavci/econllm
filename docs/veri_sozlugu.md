# Veri sözlüğü

Tüm veri `data/` altında sabitlenmiştir. Veri dönemi 2024-01-01 – 2026-09-10; kesim tarihinden sonraya ait satır yoktur.
Her dosyanın kaynağı, indirme zamanı ve SHA-256 özeti `data/manifest.json` içindedir.

## Yapılandırılmış veri

### `data/fiyat/<KOD>.parquet` — günlük fiyat (49 hisse + XU100)
Kaynak: Yahoo Finance (`<KOD>.IS`, `XU100.IS`). İndeks: `tarih` (işlem günü).

| Alan | Birim | Açıklama |
|---|---|---|
| `acilis`, `yuksek`, `dusuk`, `kapanis` | TL | Bölünme ve temettüye göre düzeltilmiş fiyatlar (getiri ve gösterge hesaplarında kullanılır) |
| `ham_kapanis` | TL | Yalnız bölünmeye göre düzeltilmiş kapanış |
| `hacim` | lot | Günlük işlem hacmi |

### `data/bilanco/<KOD>.parquet` — çeyreklik mali tablo kalemleri (uzun biçim)
Kaynak: İş Yatırım mali tablolar. Kesim tarihine kadar KAP'ta yayımlanmamış dönemler dosyaya alınmaz.

| Alan | Açıklama |
|---|---|
| `kod` | Hisse kodu |
| `kalem_kodu`, `kalem_adi` | İş Yatırım kalem kodu ve Türkçe adı (ör. `3C` Satış Gelirleri) |
| `yil`, `ay` | Dönem (ay: 3, 6, 9, 12) |
| `deger` | TL. Gelir tablosu ve nakit akış kalemleri yıl başından beri birikimlidir |
| `mali_grup` | `1` sanayi/ticaret, `2`/`3` finans kuruluşları |

### `data/kap/finansal_rapor_tarihleri.parquet` — bilanço açıklama zamanları
Kaynak: KAP bildirim sorgusu, bildirim sınıfı FR.

| Alan | Açıklama |
|---|---|
| `kod`, `yil`, `ceyrek` | Hisse ve mali dönem (çeyrek 1–4) |
| `donem_turu` | 3 Aylık / 6 Aylık / 9 Aylık / Yıllık |
| `yayin_zamani` | Bildirimin KAP'ta yayımlandığı an (point-in-time anahtarı) |
| `bildirim_no`, `konu`, `gec_bildirim` | KAP bildirim numarası, konu başlığı, geç bildirim işareti |

### `data/makro/*.parquet` — makro seriler
| Dosya | Kaynak | Alanlar |
|---|---|---|
| `usdtry`, `eurtry` | Yahoo Finance (`USDTRY=X`, `EURTRY=X`) | `tarih`, `deger`, `yayin_tarihi` |
| `politika_faizi` | TCMB | `tarih` (değişiklik günü), `deger` (%), `yayin_tarihi` |
| `tufe` | TÜİK | `tarih` (ay), `yillik` (%), `aylik` (%), `yayin_tarihi` (kuralla türetilmiş: izleyen ayın 3'ü ya da sonraki iş günü) |
| `fed` | Federal Reserve (FRED: DFEDTARU, DFEDTARL) | `tarih` (değişiklik günü), `ust`, `alt` (%), `yayin_tarihi` |

## Yapılandırılmamış veri

### `data/haber/olaylar.json` — haber / bildirim olayları
Kaynak: KAP özel durum açıklamaları (bildirim sınıfı ODA). Yalnız üst veri saklanır.

| Alan | Açıklama |
|---|---|
| `hisse`, `yayin_zamani` | İlgili hisse ve yayın anı |
| `baslik`, `ozet` | Bildirimin konu başlığı ve özet satırı (kaynağın kendi ifadesi) |
| `etiketler` | Anahtar sözcükle atanan olay kategorileri (bilanco, temettu, sermaye, borclanma, sozlesme, yatirim, kurumsal, …) |
| `kaynak`, `url` | "KAP" ve bildirimin adresi |

### `data/konusma/kaynaklar.json` — konuşma (video dökümü) özellikleri
Varsa: `source_id`, `kanal`, `baslik`, `yayin_zamani`, `url`, `zaman_araligi`, `konular`, `iddialar`, `durus`.
Dosya yoksa `get_speech_features` aracı "kaynak yok" yumuşak uyarısı döndürür.

### `rag/bilgi_tabani.json` — bilgi tabanı
`id`, `baslik`, `icerik`, `etiketler`, `kaynak` (tür, ad, parametre). Sayısal piyasa verisi içermez.

## Türetilmiş özellikler (araçlarda hesaplanır, saklanmaz)

| Özellik | Tanım | Araç |
|---|---|---|
| Günlük/ileri getiri | `kapanis[t+N] / kapanis[t] - 1` | tümü |
| Medyana fark (lag score) | Hisse getirisi − emsal grubu medyan getirisi (yüzde puan) | `rank_sector_relative_strength` |
| RSI14, MACD(12,26,9), Bollinger(20,2), ATR14 | Standart tanımlar | `calculate_indicators` |
| KAMA(10,2,30), KAMA eğimi (5 gün) | Kaufman uyarlanabilir ortalaması | `calculate_indicators` |
| Supertrend(10,3), Ichimoku(9,26,52) | Trend durumu, bulut konumu (+1/0/−1) | `calculate_indicators` |
| Hacim z-skoru | Hacmin önceki 20 günün ortalamasına göre z-skoru | `calculate_indicators` |
| RSI yerel dibi | RSI ≤ 40 ve son 10 günün en düşüğü | `detect_reversal_events` |
| Olay bayrakları | 15 olay türü (`src/econllm/araclar/olaylar.py`) | `detect_reversal_events` |
| Piyasa rejimi | XU100 > SMA50 (yükselen); 20 günlük oynaklık > 252 günlük medyan (yüksek) | `detect_reversal_events` |
| Haftanın günü etiketleri | ISO hafta + gün; koşul ve hedef günlerinin bileşik getirisi | `test_weekday_pattern` |
| FAVÖK, FAVÖK marjı | Brüt kâr − faaliyet giderleri + amortisman; / hasılat | `get_fundamental_metrics` |
| Net Borç/FAVÖK | (Finansal borç − nakit − finansal yatırım) / son 4 çeyrek FAVÖK | `get_fundamental_metrics` |
| ROE, ROA | Son 4 çeyrek net kâr / özkaynak, / toplam varlık | `get_fundamental_metrics` |
| Açıklama sonrası anormal getiri | Hisse getirisi − XU100 (ya da sektör sepeti) getirisi; 1/5/20 gün | `calculate_fundamental_change` |
| Kur–hisse ilişkisi | Haftalık korelasyon; kurun yükseldiği haftalarda hissenin yükselme oranı | `get_macro_context` |
| Destek/direnç bölgeleri | ±5 günlük pivotların tolerans içinde kümelenmesi | `find_support_resistance` |

## Çalışma evreni
`config/evren.json`: ödev dokümanındaki 30 çekirdek hisse + yalnızca emsal karşılaştırması için 19 ek hisse; her hisse için
sektör, emsal grubu ve mali tablo tipi.
