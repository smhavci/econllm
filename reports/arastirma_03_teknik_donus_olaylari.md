# Senaryo 3 - Teknik dönüş olayları

> Bu rapor eğitim ve araştırma amaçlıdır. Sayılar deterministik araç çıktılarıdır; tarihsel sonuçlar gelecek getiriyi garanti etmez ve yatırım tavsiyesi değildir.

Veri dönemi: 2024-01-01 - 2026-09-10 (analiz tarihi 2026-09-10).

## Olay aileleri (30 hisse havuzu, 5 günlük ufuk)

Başarı = olaydan 5 gün sonraki kapanış beklenen yönde. Ortalama getiri, hisse bazlı ortalamaların olay sayısıyla ağırlıklı ortalamasıdır.

| Olay türü | Beklenen yön | Olay | Tamamlanan | Başarılı | Başarı % | Ort. 5g getiri % |
|---|---|---|---|---|---|---|
| bollinger_lower_touch | yukarı | 691 | 688 | 393 | 57.12 | 1.14 |
| bollinger_upper_touch | aşağı | 1081 | 1064 | 461 | 43.33 | 0.89 |
| bollinger_middle_test | yukarı | 1990 | 1971 | 982 | 49.82 | 0.44 |
| rsi_trough | yukarı | 418 | 413 | 259 | 62.71 | 1.64 |
| rsi_peak | aşağı | 781 | 773 | 378 | 48.9 | 0.04 |
| supertrend_flip_up | yukarı | 284 | 279 | 145 | 51.97 | 0.21 |
| supertrend_flip_down | aşağı | 295 | 295 | 128 | 43.39 | 0.86 |
| kama_cross_up | yukarı | 1421 | 1403 | 750 | 53.46 | 0.98 |
| kama_cross_down | aşağı | 1414 | 1409 | 688 | 48.83 | 0.34 |
| kama_slope_up | yukarı | 694 | 681 | 327 | 48.02 | 0.14 |
| kama_slope_down | aşağı | 687 | 684 | 307 | 44.88 | 0.88 |
| ichimoku_breakout_up | yukarı | 491 | 481 | 240 | 49.9 | 0.55 |
| ichimoku_breakdown | aşağı | 492 | 491 | 235 | 47.86 | 0.59 |
| ichimoku_cloud_rejection | aşağı | 374 | 368 | 165 | 44.84 | 0.75 |
| ichimoku_return_into_cloud | aşağı | 402 | 400 | 210 | 52.5 | -0.01 |


## Alt Bollinger bandı dokunuşu - hisse bazında

Net getiri: olaydan sonraki gün kapanışta giriş, 5 gün elde tutma, işlem maliyeti dahil.

| Hisse | Olay | Başarılı | Başarısız | Başarı % | Ort. 5g % | RSI dibi+yüksek hacim olay | Supertrend düşüş+bulut altı olay | Backtest ort. net % | Kazanma % | XU100 farkı (puan) | İstatistik dışı olay |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ASELS | 18 | 13 | 5 | 72.22 | 3.75 | 2 | 6 | 1.57 | 72.22 | 0.11 | 0 |
| TUPRS | 24 | 15 | 9 | 62.5 | 2.07 | 6 | 12 | 0.88 | 54.17 | 0.11 | 0 |
| BIMAS | 16 | 11 | 5 | 68.75 | 3.06 | 4 | 5 | 2.05 | 75.0 | 1.11 | 0 |
| THYAO | 28 | 16 | 12 | 57.14 | 1.72 | 7 | 17 | 1.11 | 53.57 | -0.19 | 1 |
| AKBNK | 19 | 10 | 9 | 52.63 | 0.91 | 3 | 11 | 2.11 | 57.89 | 0.7 | 0 |
| KCHOL | 23 | 12 | 11 | 52.17 | 0.6 | 3 | 14 | 1.11 | 56.52 | 0.21 | 0 |
| EREGL | 19 | 10 | 9 | 52.63 | 0.68 | 2 | 9 | 0.44 | 44.44 | -1.74 | 1 |
| TCELL | 30 | 15 | 14 | 51.72 | 1.0 | 5 | 16 | 1.08 | 55.17 | 0.0 | 2 |
| CCOLA | 25 | 14 | 11 | 56.0 | 0.88 | 5 | 14 | 0.17 | 56.0 | -0.17 | 0 |
| MGROS | 21 | 11 | 10 | 52.38 | -0.53 | 5 | 13 | -0.13 | 61.9 | -1.06 | 0 |
| SASA | 25 | 14 | 11 | 56.0 | 1.13 | 4 | 20 | 0.43 | 52.0 | -1.29 | 0 |
| TRALT | 14 | 9 | 5 | 64.29 | 2.47 | 3 | 9 | 3.1 | 71.43 | 0.1 | 0 |
| FROTO | 25 | 12 | 13 | 48.0 | 0.63 | 9 | 18 | 0.66 | 56.0 | 0.37 | 2 |
| ENKAI | 19 | 14 | 5 | 73.68 | 1.5 | 2 | 8 | 0.98 | 57.89 | -0.04 | 0 |
| PGSUS | 26 | 19 | 6 | 76.0 | 2.07 | 5 | 22 | 1.9 | 64.0 | -0.23 | 2 |
| MPARK | 31 | 21 | 10 | 67.74 | 1.05 | 4 | 16 | 0.81 | 50.0 | 0.87 | 1 |
| EKGYO | 22 | 15 | 7 | 68.18 | 3.27 | 6 | 12 | 2.61 | 68.18 | 0.68 | 0 |
| GUBRF | 22 | 13 | 9 | 59.09 | 2.08 | 2 | 7 | 1.52 | 59.09 | -0.27 | 0 |
| TURSG | 27 | 14 | 13 | 51.85 | 2.14 | 3 | 9 | 1.51 | 55.56 | 0.29 | 0 |
| ENJSA | 21 | 14 | 7 | 66.67 | 1.3 | 6 | 11 | 1.72 | 66.67 | 0.45 | 0 |
| TTKOM | 26 | 15 | 11 | 57.69 | 0.76 | 3 | 11 | 0.46 | 53.85 | -0.31 | 1 |
| OYAKC | 21 | 9 | 12 | 42.86 | -1.37 | 2 | 11 | -1.45 | 38.1 | -2.22 | 0 |
| AKSEN | 28 | 15 | 13 | 53.57 | -0.22 | 5 | 10 | -0.68 | 39.29 | -1.11 | 0 |
| ISMEN | 22 | 14 | 8 | 63.64 | 1.15 | 2 | 15 | -0.07 | 45.45 | -1.01 | 0 |
| ARCLK | 29 | 13 | 16 | 44.83 | -0.49 | 4 | 19 | 0.04 | 37.93 | -1.49 | 0 |
| ECILC | 17 | 5 | 12 | 29.41 | -1.19 | 2 | 9 | -0.94 | 41.18 | -1.19 | 0 |
| MAVI | 31 | 17 | 13 | 56.67 | 1.17 | 1 | 20 | 0.27 | 50.0 | -0.27 | 2 |
| PETKM | 21 | 12 | 9 | 57.14 | 0.36 | 4 | 15 | -0.75 | 42.86 | -2.58 | 0 |
| TOASO | 22 | 10 | 12 | 45.45 | 2.1 | 4 | 12 | 2.29 | 59.09 | 1.05 | 1 |
| KRDMD | 19 | 11 | 8 | 57.89 | 1.45 | 3 | 8 | 2.66 | 57.89 | 1.52 | 0 |


**Not:** Birleşik koşulları sağlayan olay sayıları hisse başına çok azdır (çoğu 10'un altında); bu koşullara ilişkin oranlar tek tek hisselerde güvenilir değildir. Veri 2024-01-01'de başladığı için Ichimoku bulutu ilk 78 işlem gününde hesaplanamaz.
