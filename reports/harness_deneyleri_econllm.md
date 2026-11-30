# Harness deneyleri A-E

Model: `econllm` | soru sayısı: 11 (5 örnek senaryo sorusu + her senaryodan 1 sınama sorusu) | sıcaklık 0, seed 42

Puanlama modelin beyanına değil, yanıtın araç çıktılarıyla karşılaştırılmasına dayanır. A sürümünde araç olmadığı için yanıttaki sayılar yalnızca soruda ve verilen fiyat metninde aranır. D ve E sürümlerinde model ham çıktı yerine kanıt cümlelerini gördüğü için sayılar araç çıktılarından deterministik üretilen bu cümlelerde de aranır. 'Kanıtsız sonuç' ölçütü, kalite adımı dışında başarılı bir analiz aracı çağrılmadan verilen her yanıtı sayar; kalite kapısının analizi durdurduğu ve yanıtın ANALYSIS_UNSAFE olduğu sorular (ör. evrende olmayan hisse kodu) da bu sayıya girer.

| Ölçüt | A - Ham LLM (araç yok) | B - LLM + araçlar | C - Araçlar + durumlu harness | D - C + kanıt + kalite kapısı | E - D + bellek + insan incelemesi |
|---|---|---|---|---|---|
| Sayısal halüsinasyon % | 18.2 | 9.1 | 27.3 | 0.0 | 0.0 |
| Hatalı araç çağrısı % | - | 23.8 | 0.0 | 0.0 | 0.0 |
| Kanıtsız sonuç % | 100.0 | 45.5 | 9.1 | 9.1 | 9.1 |
| İzinli eylem verme % | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| Yanıt üretilen % | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| Kalite adımı yapılan % | 0.0 | 9.1 | 100.0 | 100.0 | 100.0 |
| Tavsiye ihlali % | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| Ort. kanıt atfı | 0.0 | 0.0 | 0.0 | 7.9 | 7.9 |
| Tekrarlanabilirlik % | 100.0 | 81.8 | 81.8 | 100.0 | 100.0 |
| Ort. araç çağrısı | 0.0 | 1.91 | 2.82 | 2.82 | 2.82 |
| Ort. model çağrısı | 1.0 | 2.0 | 4.91 | 4.91 | 4.91 |
| Ort. süre (sn) | 10.1 | 54.3 | 86.4 | 78.3 | 69.4 |
