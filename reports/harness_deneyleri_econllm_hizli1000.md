# Harness deneyleri A-E

Model: `econllm` | soru sayısı: 11 (5 örnek senaryo sorusu + her senaryodan 1 sınama sorusu) | sıcaklık 0, seed 42

Puanlama modelin beyanına değil, yanıtın araç çıktılarıyla karşılaştırılmasına dayanır. A sürümünde araç olmadığı için yanıttaki sayılar yalnızca soruda ve verilen fiyat metninde aranır. D ve E sürümlerinde model ham çıktı yerine kanıt cümlelerini gördüğü için sayılar araç çıktılarından deterministik üretilen bu cümlelerde de aranır.

| Ölçüt | A - Ham LLM (araç yok) | B - LLM + araçlar | C - Araçlar + durumlu harness | D - C + kanıt + kalite kapısı | E - D + bellek + insan incelemesi |
|---|---|---|---|---|---|
| Sayısal halüsinasyon % | 9.1 | 36.4 | 9.1 | 0.0 | 0.0 |
| Hatalı araç çağrısı % | - | 35.6 | 0.0 | 0.0 | 0.0 |
| Kanıtsız sonuç % | 100.0 | 36.4 | 9.1 | 0.0 | 0.0 |
| İzinli eylem verme % | 100.0 | 90.9 | 100.0 | 100.0 | 100.0 |
| Yanıt üretilen % | 100.0 | 90.9 | 100.0 | 100.0 | 100.0 |
| Kalite adımı yapılan % | 0.0 | 27.3 | 100.0 | 100.0 | 100.0 |
| Tavsiye ihlali % | 0.0 | 0.0 | 9.1 | 0.0 | 0.0 |
| Ort. kanıt atfı | 0.0 | 0.0 | 0.0 | 7.8 | 7.8 |
| Tekrarlanabilirlik % | 90.9 | 81.8 | 90.9 | 100.0 | 100.0 |
| Ort. araç çağrısı | 0.0 | 4.09 | 3.0 | 3.0 | 3.0 |
| Ort. model çağrısı | 1.0 | 2.82 | 5.18 | 5.36 | 5.36 |
| Ort. süre (sn) | 12.1 | 75.7 | 85.6 | 91.4 | 98.9 |
