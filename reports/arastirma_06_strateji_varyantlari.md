# Önizlenebilir strateji uzayı: A-E varyantları

> Bu rapor eğitim ve araştırma amaçlıdır. Sayılar deterministik hesaptır.

Her varyant bir öncekinin üstüne bir kanıt katmanı ekler; hepsi aynı kurallarla test edilir: sinyal t günü kapanışında oluşur, giriş t+1 kapanışı, 10 işlem günü elde tutma, gidiş-dönüş maliyeti %0.3. Evren: 30 çekirdek hisse. Filtreler yalnızca sinyal günü bilinen bilgiyi kullanır (bilanço için KAP yayın zamanı).

| Varyant | Kullanılan kanıt |
|---|---|
| A | Alt Bollinger bandına dokunuş (yeni dönem) |
| B | A + hisse 20 günde emsal medyanının en az 3 puan gerisinde |
| C | B + o gün kamuya açık son bilanço 'kötüleşen' sınıfında değil |
| D | C + USD/TRY son 20 günde %5'ten fazla artmamış |
| E | D + son 10 günde dava/ceza etiketli KAP bildirimi yok |


## Dönem: egitim (2024-01-01 - 2025-06-30)

| Varyant | Sinyal | İşlem | Ort. net getiri % | Kazanma % | Azami düşüş % | Sharpe | XU100 farkı (puan) |
|---|---|---|---|---|---|---|---|
| A (Teknik) | 386 | 373 | 0.77 | 53.35 | -93.95 | 0.53 | -0.64 |
| B (A + sektor goreli) | 122 | 119 | 0.35 | 56.3 | -65.8 | 0.23 | -0.73 |
| C (B + temel) | 73 | 72 | 0.61 | 59.72 | -55.35 | 0.41 | -0.71 |
| D (C + makro) | 73 | 72 | 0.61 | 59.72 | -55.35 | 0.41 | -0.71 |
| E (D + haber baglami) | 70 | 69 | 0.51 | 59.42 | -55.35 | 0.34 | -0.83 |


## Dönem: sinama (2025-07-01 - 2026-09-10)

| Varyant | Sinyal | İşlem | Ort. net getiri % | Kazanma % | Azami düşüş % | Sharpe | XU100 farkı (puan) |
|---|---|---|---|---|---|---|---|
| A (Teknik) | 305 | 292 | 2.1 | 58.56 | -53.81 | 1.56 | -0.16 |
| B (A + sektor goreli) | 106 | 103 | 1.77 | 54.37 | -32.65 | 1.28 | 0.52 |
| C (B + temel) | 73 | 70 | 1.56 | 52.86 | -34.21 | 1.11 | 0.55 |
| D (C + makro) | 73 | 70 | 1.56 | 52.86 | -34.21 | 1.11 | 0.55 |
| E (D + haber baglami) | 73 | 70 | 1.56 | 52.86 | -34.21 | 1.11 | 0.55 |


## Yorum sınırları

- Eşikler (3 puan, %5, 10 gün) sonuçlara bakılmadan önce sabitlenmiştir; en iyi sonucu verecek şekilde aranmamıştır.
- Katman eklendikçe sinyal sayısı azalır; az sayıda işleme dayanan sonuçlar güvenilir değildir.
- İşlemler tarih sırasıyla art arda bileşiklenir; aynı anda açık pozisyonlar ayrı sermaye olarak modellenmemiştir.
- 'Eğitim' ve 'sınama' dönemleri arasındaki fark, kuralın dönemden döneme kararlı olmadığını gösterebilir.
- Geçmiş test sonucu gelecek getiriyi garanti etmez; bu tablo yatırım tavsiyesi değildir.
