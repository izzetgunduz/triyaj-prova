"""Gemini API ile sentetik (yapay) eğitim verisi üretir.

Kullanım:
    python scripts/sentetik_uret.py            # tam üretim (~460 örnek)
    python scripts/sentetik_uret.py --deneme   # sadece 1 parti (20 örnek), test için

Çıktı: data/train_raw.jsonl  (her parti bittikçe dosyaya eklenir)
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from kontrol import sorunlari_bul  # Aynı klasördeki kontrol.py'yi yeniden kullanıyoruz

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
PARTI_BOYUTU = 20

KURALLAR = Path("docs/etiketleme_kurallari.md").read_text(encoding="utf-8")
TEST_YOLU = Path("data/test.jsonl")
CIKTI_YOLU = Path("data/train_raw.jsonl")

# (açıklama, toplam adet) — her biri 20'lik partiler halinde üretilir
PLAN = [
    ("ENKAZ, aciliyet 5: enkaz altında canlı, ses geliyor, mahsur kalan insanlar", 60),
    ("ENKAZ, aciliyet 5: 'enkaz' kelimesi HİÇ geçmeyen mesajlar (tavan çöktü, betonun altındayız, kolon patladı...)", 40),
    ("TIBBI, aciliyet 4 veya 5: kanama, kırık, doğum, insülin, diyaliz, kalp ilacı, gaz kaçağı, yangın", 60),
    ("BARINMA, aciliyet 3: sokakta kalanlar, soğuk, çadır ve battaniye ihtiyacı", 40),
    ("GIDA_SU, aciliyet 2 veya 3: su, gıda, bebek maması ihtiyacı (kurallara göre 2 mi 3 mü dikkat et)", 50),
    ("BILGI, aciliyet 2: yol, hastane, toplanma alanı, elektrik, artçı deprem soruları", 40),
    ("ALAKASIZ, aciliyet 1: geçmiş olsun, reklam, siyasi yorum, takipçi isteme; bazılarında 'enkaz' ya da 'deprem' kelimesi geçsin (tuzak)", 50),
    ("durum COZULDU, aciliyet 1: yardım ulaştı, kurtarıldı, iptal edin; kategori çözülen ihtiyacın kategorisi olsun", 50),
    ("Çoklu ihtiyaç: tek mesajda birden fazla ihtiyaç var; kategori EN ACİL olana göre seçilsin", 40),
    ("Adressiz, çok kısa veya çok dağınık mesajlar (sadece 'yardım edin acil', emoji, tamamı büyük harf); tüm kategorilerden karışık", 30),
]

ISTEM_SABLONU = """Sen bir afet koordinasyon sistemi için Türkçe eğitim verisi üreten bir uzmansın.
Erzincan'da büyük bir deprem olduğunu düşün. Vatandaşların sosyal medya, WhatsApp ve ihbar
formlarından gönderdiği yardım mesajlarını ve her birinin doğru etiketini üret.

ETİKETLEME KURALLARI (bunlara harfiyen uy):
{kurallar}

BU PARTİNİN KONUSU: {konu}

ÜRETİM KURALLARI:
- Tam olarak {adet} farklı örnek üret.
- Mesajlar gerçek insanlar gibi yazılsın: Türkçe karakter kullanmayanlar, harf hataları,
  kısaltmalar (mah, sk, no, apt), noktalama olmaması, "acil acil", bazen büyük harf.
- Uzunluklar çeşitli olsun: 3 kelimelik mesajlardan 40 kelimelik mesajlara kadar.
- Erzincan'daki gerçekçi mahalle adlarını ve sokak numaralarını kullan; bazı mesajlarda adres hiç olmasın.
- Her mesaj birbirinden farklı olsun; aynı kalıbı tekrar etme.
- mahalle alanına sadece mahalle adını, düzgün Türkçe karakterlerle yaz (ör. "İnönü").
- adres alanını düzgün yaz (ör. "15. Sokak No 4"); mesajda yoksa null.
"""

# Gemini'yi tam olarak bu yapıda JSON üretmeye zorlayan şema
CEVAP_SEMASI = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "mesaj": {"type": "string"},
            "beklenen": {
                "type": "object",
                "properties": {
                    "kategori": {"type": "string",
                                 "enum": ["ENKAZ", "TIBBI", "BARINMA", "GIDA_SU", "BILGI", "ALAKASIZ"]},
                    "aciliyet": {"type": "integer", "minimum": 1, "maximum": 5},
                    "kisi_sayisi": {"type": ["integer", "null"]},
                    "mahalle": {"type": ["string", "null"]},
                    "adres": {"type": ["string", "null"]},
                    "durum": {"type": "string", "enum": ["AKTIF", "COZULDU"]},
                },
                "required": ["kategori", "aciliyet", "kisi_sayisi", "mahalle", "adres", "durum"],
            },
        },
        "required": ["mesaj", "beklenen"],
    },
}


class GeminiHatasi(Exception):
    pass


class GunlukKotaDoldu(Exception):
    pass


def mesaj_anahtari(metin):
    """Tekrarları yakalamak için mesajı sadeleştirir (küçük harf, sadece harf/rakam)."""
    return re.sub(r"[^a-z0-9çğıöşü]", "", metin.lower())


def parti_uret(client, konu, adet):
    """Gemini'den bir parti örnek ister ve ham listeyi döndürür."""
    istem = ISTEM_SABLONU.format(kurallar=KURALLAR, konu=konu, adet=adet)
    for deneme in range(1, 4):
        try:
            yanit = client.models.generate_content(
                model=MODEL,
                contents=istem,
                config=types.GenerateContentConfig(
                    temperature=1.0,
                    response_mime_type="application/json",
                    response_json_schema=CEVAP_SEMASI,
                ),
            )
            return json.loads(yanit.text)
        except Exception as e:  # Kota, ağ ya da bozuk JSON hatası
            if "PerDay" in str(e):  # Günlük kota: beklemek işe yaramaz, hemen dur
                raise GunlukKotaDoldu(MODEL) from e
            bekle = 20 * deneme
            print(f"   ⚠️ Hata ({e.__class__.__name__}: {str(e)[:120]}). {bekle} sn sonra tekrar...")
            time.sleep(bekle)
    raise GeminiHatasi("3 denemede de cevap alınamadı")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true", help="Sadece 1 parti üret")
    parser.add_argument("--basla", type=int, default=1,
                        help="PLAN listesinde kaçıncı konudan başlanacak (1'den başlar)")
    args = parser.parse_args()

    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("❌ GEMINI_API_KEY bulunamadı. .env dosyasını kontrol et.")
    client = genai.Client()  # Anahtarı GEMINI_API_KEY ortam değişkeninden okur

    # Test setindeki mesajlar eğitime ASLA karışmamalı (veri sızıntısı olur)
    gorulen = {mesaj_anahtari(json.loads(s)["mesaj"])
               for s in TEST_YOLU.read_text(encoding="utf-8").splitlines() if s.strip()}
    if CIKTI_YOLU.exists():  # Önceki çalıştırmadan kalanlar varsa onları da tekrar sayma
        gorulen |= {mesaj_anahtari(json.loads(s)["mesaj"])
                    for s in CIKTI_YOLU.read_text(encoding="utf-8").splitlines() if s.strip()}

    plan = PLAN[:1] if args.deneme else PLAN[args.basla - 1:]
    toplam_kabul = toplam_red = 0

    print(f"🤖 Model: {MODEL}")
    for konu, hedef in plan:
        parti_sayisi = 1 if args.deneme else -(-hedef // PARTI_BOYUTU)  # yukarı yuvarlama
        print(f"\n📦 {konu[:70]}... ({parti_sayisi} parti)")
        for _ in range(parti_sayisi):
            try:
                ornekler = parti_uret(client, konu, PARTI_BOYUTU)
            except GunlukKotaDoldu:
                sira = PLAN.index((konu, hedef)) + 1
                print(f"\n⛔ {MODEL} için günlük ücretsiz kota doldu. Üretilenler kaydedildi.")
                print(f"   .env'de GEMINI_MODEL'i değiştirip şununla devam et:")
                print(f"   python scripts/sentetik_uret.py --basla {sira}")
                return
            except GeminiHatasi as e:
                print(f"   ❌ {e}, bu parti atlandı")
                continue

            kabul = []
            for ornek in ornekler:
                anahtar = mesaj_anahtari(ornek.get("mesaj", ""))
                if sorunlari_bul(ornek) or not anahtar or anahtar in gorulen:
                    toplam_red += 1
                    continue
                gorulen.add(anahtar)
                kabul.append(ornek)

            with CIKTI_YOLU.open("a", encoding="utf-8") as f:
                for ornek in kabul:
                    f.write(json.dumps(ornek, ensure_ascii=False) + "\n")
            toplam_kabul += len(kabul)
            print(f"   ✅ {len(kabul)}/{len(ornekler)} kabul edildi (toplam: {toplam_kabul})")
            time.sleep(2)  # Ücretsiz kotayı zorlamamak için kısa bekleme

    print(f"\n🏁 Bitti: {toplam_kabul} örnek kabul, {toplam_red} örnek elendi → {CIKTI_YOLU}")


if __name__ == "__main__":
    main()