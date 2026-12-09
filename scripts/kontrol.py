"""JSONL veri dosyasını şemaya göre kontrol eder ve dağılımı gösterir.
Kullanım: python scripts/kontrol.py data/test.jsonl
"""
import json
import sys
from collections import Counter
from pathlib import Path

KATEGORILER = {"ENKAZ", "TIBBI", "BARINMA", "GIDA_SU", "BILGI", "ALAKASIZ"}
DURUMLAR = {"AKTIF", "COZULDU"}
ALANLAR = {"kategori", "aciliyet", "kisi_sayisi", "mahalle", "adres", "durum"}


def sorunlari_bul(ornek):
    """Bir örnekteki şema hatalarını liste olarak döndürür."""
    sorunlar = []
    if not isinstance(ornek.get("mesaj"), str) or not ornek["mesaj"].strip():
        sorunlar.append("mesaj boş veya yok")

    b = ornek.get("beklenen")
    if not isinstance(b, dict):
        return sorunlar + ["'beklenen' alanı yok"]

    if set(b) != ALANLAR:
        sorunlar.append(f"eksik/fazla alan: {sorted(set(b) ^ ALANLAR)}")
    if b.get("kategori") not in KATEGORILER:
        sorunlar.append(f"geçersiz kategori: {b.get('kategori')!r}")
    if type(b.get("aciliyet")) is not int or not 1 <= b["aciliyet"] <= 5:
        sorunlar.append(f"aciliyet 1-5 arası tam sayı olmalı: {b.get('aciliyet')!r}")
    kisi = b.get("kisi_sayisi")
    if kisi is not None and (type(kisi) is not int or kisi < 0):
        sorunlar.append(f"kisi_sayisi null ya da pozitif tam sayı olmalı: {kisi!r}")
    if b.get("durum") not in DURUMLAR:
        sorunlar.append(f"geçersiz durum: {b.get('durum')!r}")
    return sorunlar


def main():
    yol = Path(sys.argv[1] if len(sys.argv) > 1 else "data/test.jsonl")
    satirlar = yol.read_text(encoding="utf-8").splitlines()

    hata_sayisi = 0
    kategori_sayac, aciliyet_sayac, durum_sayac = Counter(), Counter(), Counter()

    for no, satir in enumerate(satirlar, start=1):
        if not satir.strip():
            continue
        try:
            ornek = json.loads(satir)
        except json.JSONDecodeError as e:
            print(f"❌ Satır {no}: JSON bozuk → {e}")
            hata_sayisi += 1
            continue

        sorunlar = sorunlari_bul(ornek)
        if sorunlar:
            hata_sayisi += 1
            print(f"❌ Satır {no}: " + " | ".join(sorunlar))
            continue

        b = ornek["beklenen"]
        kategori_sayac[b["kategori"]] += 1
        aciliyet_sayac[b["aciliyet"]] += 1
        durum_sayac[b["durum"]] += 1

    print("\n📊 Kategori dağılımı:")
    for k in sorted(KATEGORILER):
        print(f"   {k:10} {kategori_sayac[k]:3}  {'█' * kategori_sayac[k]}")
    print("📊 Aciliyet:", dict(sorted(aciliyet_sayac.items())))
    print("📊 Durum:   ", dict(durum_sayac))
    print(f"\n{'✅ Hata yok' if hata_sayisi == 0 else f'⚠️ {hata_sayisi} hatalı satır'}"
          f" — toplam {sum(kategori_sayac.values())} geçerli örnek")
    sys.exit(1 if hata_sayisi else 0)


if __name__ == "__main__":
    main()