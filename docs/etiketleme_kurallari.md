# Etiketleme Kuralları

Her mesaj için model şu JSON'u üretir:

| Alan | Tip | Değerler |
|---|---|---|
| kategori | metin | ENKAZ, TIBBI, BARINMA, GIDA_SU, BILGI, ALAKASIZ |
| aciliyet | sayı | 1–5     |
| kisi_sayisi | sayı veya null | Mesajda geçmiyorsa null |
| mahalle | metin veya null | Sadece mahalle adı, ör. "Cumhuriyet" |
| adres | metin veya null | Sokak/no gibi kalan kısım |
| durum | metin | AKTIF, COZULDU |

## Aciliyet
- **5:** Enkaz altında canlı / ses var, nefes alamıyor, ağır kanama, başlamış doğum
- **4:** Ağır yaralı, acil ilaç (insülin, diyaliz, kalp), risk altında bebek/yaşlı, yangın, gaz kaçağı
- **3:** Mahsur ama güvende; soğukta barınma ihtiyacı; bebek/yaşlı/hasta için gıda-su ihtiyacı; 24 saatten uzun susuzluk/açlık
- **2:** Genel gıda, su, battaniye ihtiyacı; tüm BILGI soruları
- **1:** Geçmiş olsun, alakasız içerik; durumu COZULDU olan her mesaj

## Özel durumlar
- Birden fazla ihtiyaç varsa **en acil olanın** kategorisi seçilir.
- "Yardım geldi", "iptal", "kurtarıldı" → durum COZULDU, aciliyet 1.
- "Enkaz" kelimesinin geçmesi tek başına ENKAZ demek değildir; anlama bakılır.
- `adres` ve `mahalle` = olayın ya da mesajı atanın konumu. Sorulan yer (hastane, yol) adres değildir → null.
- İhtiyaç bildiren soru ("su nereden bulabiliriz") → ihtiyacın kategorisi. Genel durum sorusu (yol, hastane, elektrik) → BILGI.
- `kisi_sayisi` sadece mesajda açıkça geçiyorsa yazılır. Tek bir kişiden bahsediliyorsa ("annem", "dedem") → 1.
- COZULDU mesajlarında kategori, çözülen ihtiyacın kategorisidir.