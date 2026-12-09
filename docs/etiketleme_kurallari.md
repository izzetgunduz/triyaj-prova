# Etiketleme Kuralları

Her mesaj için model şu JSON'u üretir:

| Alan | Tip | Değerler |
|---|---|---|
| kategori | metin | ENKAZ, TIBBI, BARINMA, GIDA_SU, BILGI, ALAKASIZ |
| aciliyet | sayı | 1–5 |
| kisi_sayisi | sayı veya null | Mesajda geçmiyorsa null |
| mahalle | metin veya null | Sadece mahalle adı, ör. "Cumhuriyet" |
| adres | metin veya null | Sokak/no gibi kalan kısım |
| durum | metin | AKTIF, COZULDU |

## Aciliyet
- **5:** Enkaz altında canlı / ses var, nefes alamıyor, ağır kanama
- **4:** Ağır yaralı, acil ilaç (insülin, diyaliz), risk altında bebek/yaşlı, yangın, gaz kaçağı
- **3:** Mahsur ama güvende; soğukta çocuk/yaşlı ile barınma ihtiyacı
- **2:** Genel gıda, su, battaniye ihtiyacı
- **1:** Bilgi, geçmiş olsun, çözüldü/iptal, alakasız

## Özel durumlar
- Birden fazla ihtiyaç varsa **en acil olanın** kategorisi seçilir.
- "Yardım geldi", "iptal", "kurtarıldı" → durum COZULDU, aciliyet 1.
- "Enkaz" kelimesinin geçmesi tek başına ENKAZ demek değildir; anlama bakılır.