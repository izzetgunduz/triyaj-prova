"""Bir Ollama modelini elle yazılmış test setinde çalıştırır ve başarısını ölçer.

Kullanım:
    python scripts/degerlendir.py --model gemma4:e2b --istem uzun
    python scripts/degerlendir.py --model triyaj-gemma --istem kisa

Çıktılar:
    sonuclar/<model>_<istem>.jsonl   -> her test mesajı için modelin cevabı
    sonuclar/ozet.csv                -> her çalıştırmanın metrik özeti (sunum tablosu)
"""
import argparse
import csv
import json
import re
import time
from pathlib import Path

import ollama

from kontrol import sorunlari_bul

TEST_YOLU = Path("data/test.jsonl")
SONUC_KLASORU = Path("sonuclar")
KURALLAR = Path("docs/etiketleme_kurallari.md").read_text(encoding="utf-8")

# Fine-tune edilmiş model bu kısa talimatla eğitilecek
KISA_ISTEM = (
    "Sen bir afet ihbar triyaj sistemisin. Gelen mesajı analiz et ve sadece JSON döndür: "
    '{"kategori", "aciliyet", "kisi_sayisi", "mahalle", "adres", "durum"}'
)

# Hazır model kuralları bilmediği için ona kuralların tamamını veriyoruz (adil karşılaştırma)
UZUN_ISTEM = f"""Sen bir afet ihbar triyaj sistemisin. Gelen Türkçe yardım mesajını aşağıdaki
kurallara göre analiz et. Cevap olarak SADECE tek bir JSON nesnesi döndür, başka hiçbir şey yazma.

{KURALLAR}

Çıktı örneği:
{{"kategori": "ENKAZ", "aciliyet": 5, "kisi_sayisi": 2, "mahalle": "Cumhuriyet", "adres": "3. Sokak No 12", "durum": "AKTIF"}}
"""

KISALTMALAR = {"sk": "sokak", "sok": "sokak", "sokagi": "sokak", "cad": "caddesi", "cd": "caddesi",
               "cadde": "caddesi", "apt": "apartmani", "apartman": "apartmani", "mah": "",
               "mahallesi": "", "mahalle": "", "nolu": "no", "numara": "no"}


def sadelestir(metin):
    """Adres/mahalle karşılaştırması için yazım farklarını yok sayar.
    'İnönü Mah.' ile 'inonu' ve '15. Sk No: 4' ile '15 Sokak No 4' eşit sayılır."""
    if metin is None:
        return None
    metin = metin.lower().translate(str.maketrans("çğıöşüâîû", "cgiosuaiu")).replace("i̇", "i")
    kelimeler = re.sub(r"[^a-z0-9 ]", " ", metin).split()
    kelimeler = [KISALTMALAR.get(k, k) for k in kelimeler]
    return " ".join(k for k in kelimeler if k) or None


def json_cikar(cevap):
    """Modelin cevabından ilk JSON nesnesini çıkarır (```json ... ``` bloklarını da temizler)."""
    eslesme = re.search(r"\{.*\}", cevap, re.S)
    if not eslesme:
        return None
    try:
        veri = json.loads(eslesme.group(0))
    except json.JSONDecodeError:
        return None
    return veri if isinstance(veri, dict) else None


def modele_sor(model, sistem, mesaj):
    istek = dict(model=model, options={"temperature": 0},
                 messages=[{"role": "system", "content": sistem},
                           {"role": "user", "content": mesaj}])
    try:
        yanit = ollama.chat(**istek, think=False)  # "Düşünme" modunu kapat: daha hızlı
    except Exception:
        yanit = ollama.chat(**istek)  # Model düşünme modunu desteklemiyorsa normal sor
    return yanit["message"]["content"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="Ollama model adı, ör. gemma4:e2b")
    parser.add_argument("--istem", choices=["kisa", "uzun"], default="uzun")
    args = parser.parse_args()

    sistem = KISA_ISTEM if args.istem == "kisa" else UZUN_ISTEM
    testler = [json.loads(s) for s in TEST_YOLU.read_text(encoding="utf-8").splitlines() if s.strip()]
    SONUC_KLASORU.mkdir(exist_ok=True)
    dosya_adi = re.sub(r"[^A-Za-z0-9._-]", "_", f"{args.model}_{args.istem}")
    tahmin_yolu = SONUC_KLASORU / f"{dosya_adi}.jsonl"

    sayac = dict(gecerli_json=0, kategori=0, aciliyet=0, aciliyet_yakin=0, durum=0,
                 kisi_sayisi=0, mahalle=0, tam_dogru=0, kritik_toplam=0, kritik_yakalanan=0)
    sureler = []

    print(f"🧪 {args.model} | istem: {args.istem} | {len(testler)} test mesajı\n")
    with tahmin_yolu.open("w", encoding="utf-8") as f:
        for i, test in enumerate(testler, start=1):
            b = test["beklenen"]
            basla = time.perf_counter()
            ham = modele_sor(args.model, sistem, test["mesaj"])
            sureler.append(time.perf_counter() - basla)

            t = json_cikar(ham)
            gecerli = t is not None and not sorunlari_bul({"mesaj": test["mesaj"], "beklenen": t})
            t = t if gecerli else {}  # Bozuk çıktı hiçbir alanda doğru sayılmaz

            kritik = b["aciliyet"] >= 4 and b["durum"] == "AKTIF"
            dogrular = {alan: False for alan in ("kategori", "aciliyet", "durum", "kisi_sayisi", "mahalle")}
            if gecerli:
                dogrular = {
                    "kategori": t["kategori"] == b["kategori"],
                    "aciliyet": t["aciliyet"] == b["aciliyet"],
                    "durum": t["durum"] == b["durum"],
                    "kisi_sayisi": t["kisi_sayisi"] == b["kisi_sayisi"],
                    "mahalle": sadelestir(t["mahalle"]) == sadelestir(b["mahalle"]),
                }
            sayac["gecerli_json"] += gecerli
            for alan, dogru in dogrular.items():
                sayac[alan] += dogru
            aciliyet_t = t.get("aciliyet")
            sayac["aciliyet_yakin"] += isinstance(aciliyet_t, int) and abs(aciliyet_t - b["aciliyet"]) <= 1
            sayac["tam_dogru"] += all(dogrular.values())
            if kritik:
                sayac["kritik_toplam"] += 1
                sayac["kritik_yakalanan"] += isinstance(aciliyet_t, int) and aciliyet_t >= 4

            isaret = "✅" if all(dogrular.values()) else ("⚠️" if gecerli else "❌")
            print(f"{isaret} {i:2}/{len(testler)}  {sureler[-1]:4.1f} sn  {test['mesaj'][:55]}")
            f.write(json.dumps({"mesaj": test["mesaj"], "beklenen": b, "tahmin": t,
                                "ham_cevap": ham, "dogrular": dogrular}, ensure_ascii=False) + "\n")

    n = len(testler)
    yuzde = lambda x, toplam=n: round(100 * x / toplam, 1) if toplam else 0.0
    ozet = {
        "model": args.model, "istem": args.istem,
        "gecerli_json_%": yuzde(sayac["gecerli_json"]),
        "kategori_%": yuzde(sayac["kategori"]),
        "aciliyet_%": yuzde(sayac["aciliyet"]),
        "aciliyet_±1_%": yuzde(sayac["aciliyet_yakin"]),
        "durum_%": yuzde(sayac["durum"]),
        "kisi_sayisi_%": yuzde(sayac["kisi_sayisi"]),
        "mahalle_%": yuzde(sayac["mahalle"]),
        "tam_dogru_%": yuzde(sayac["tam_dogru"]),
        "kritik_yakalama_%": yuzde(sayac["kritik_yakalanan"], sayac["kritik_toplam"]),
        "ort_sure_sn": round(sum(sureler) / n, 2),
    }

    print("\n📊 SONUÇ")
    for anahtar, deger in ozet.items():
        print(f"   {anahtar:18} {deger}")

    ozet_yolu = SONUC_KLASORU / "ozet.csv"
    yeni = not ozet_yolu.exists()
    with ozet_yolu.open("a", encoding="utf-8", newline="") as f:
        yazici = csv.DictWriter(f, fieldnames=list(ozet))
        if yeni:
            yazici.writeheader()
        yazici.writerow(ozet)
    print(f"\n💾 Detaylar: {tahmin_yolu}\n💾 Özet tablo: {ozet_yolu}")


if __name__ == "__main__":
    main()