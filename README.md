# CE477 — NHANES 2011–2023 Verisi: Nereden, Nasıl?

## 1. Veri nedir, nerede?

**NHANES (National Health and Nutrition Examination Survey)**, ABD'de CDC'ye bağlı NCHS'in yürüttüğü ulusal sağlık araştırması. Aynı kişiye üç şey yapılıyor:

1. **Anket** (evde görüşme)
2. **Fiziksel muayene** (mobil klinikte)
3. **Kan ve idrar testleri** (laboratuvar)

Veri iki yıllık dönemler halinde yayımlanıyor. Kayıt gerekmiyor, ücretsiz ve kamu malı.

- Ana sayfa (Google Sheet'e bu link): **https://wwwn.cdc.gov/nchs/nhanes/**
- Değişken arama: https://wwwn.cdc.gov/nchs/nhanes/search/default.aspx

## 2. Kullandığımız dönemler

| Dönem | URL yılı | Dosya adı kalıbı | Not |
|---|---|---|---|
| 2011–2012 | 2011 | `DEMO_G`, `GHB_G`, … | |
| 2013–2014 | 2013 | `DEMO_H`, … | |
| 2015–2016 | 2015 | `DEMO_I`, … | |
| 2017–Mart 2020 | 2017 | `P_DEMO`, `P_GHB`, … | **Önek** `P_`; COVID nedeniyle yarım kalan dönem, "pre-pandemic" dosyaları |
| 2021–2023 | 2021 | `DEMO_L`, … | Ağustos 2021–Ağustos 2023 |

## 3. Kullandığımız dosyalar (her dönem için)

| Kod | Bileşen | İçerik |
|---|---|---|
| `DEMO` | Demographics | Yaş, cinsiyet, ırk, eğitim, gelir/yoksulluk oranı, örneklem ağırlıkları |
| `BMX` | Examination | Kilo, boy, BMI, bel çevresi |
| `BPX` / `BPXO` | Examination | Tansiyon. 2011–2016 manuel (`BPX`), 2017 sonrası otomatik cihaz (`BPXO`) |
| `GHB` | Laboratory | **HbA1c** |
| `GLU` | Laboratory | **Açlık kan şekeri** (yalnızca sabah aç gelen alt örneklem) |
| `TCHOL` | Laboratory | Total kolesterol |
| `BIOPRO` | Laboratory | Biyokimya paneli: **serum kreatinin**, BUN, karaciğer enzimleri, elektrolitler |
| `ALB_CR` | Laboratory | İdrar albumin ve kreatinin → **albumin/kreatinin oranı (ACR)** |
| `DIQ` | Questionnaire | "Doktor size diyabet dedi mi?" |
| `KIQ_U` | Questionnaire | "Doktor size böbrekleriniz zayıf dedi mi?" |
| `BPQ` | Questionnaire | Yüksek tansiyon ve kolesterol teşhisi |
| `MCQ` | Questionnaire | Kalp hastalığı, kanser, **ailede diyabet** (2021–23'te yok) |
| `SMQ` | Questionnaire | Sigara |
| `PAQ` | Questionnaire | Fiziksel aktivite (2021–23'te sorular değişti) |
| `ALQ` | Questionnaire | Alkol (2017'de sorular değişti) |
| `SLQ` | Questionnaire | Uyku süresi |
| `DPQ` | Questionnaire | Depresyon (PHQ-9) |
| `DBQ` | Questionnaire | Beslenme davranışı |
| `WHQ` | Questionnaire | Kilo geçmişi |
| `DR1TOT` | Dietary | 24 saatlik beslenme kaydı: kalori, şeker, lif, tuz, yağ |

**Bir değişkenin anlamını öğrenmek için** dosyanın doküman sayfasını açın: aynı URL'de `.xpt` yerine `.htm`. Örnek: https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/GHB_L.htm (LBXGH = HbA1c %). Sayfada her değişkenin kodları, birimi ve kime sorulduğu (skip pattern) yazıyor.

## 4. Nasıl indirilir?

### Yol A — Repodaki hazır veri (en hızlı)

Birleştirilmiş tablo repoda sıkıştırılmış olarak duruyor: `data/merged/nhanes_2011_2023_pooled.csv.gz` (25 MB). Ayrıca indirmeye gerek yok.

```python
import pandas as pd
df = pd.read_csv("data/merged/nhanes_2011_2023_pooled.csv.gz", low_memory=False)
df_2015 = df[df.cycle == "2015-2016"]   # tek bir dönem
```

Colab'da (repo private olduğu için GitHub token gerekir: GitHub → Settings → Developer settings → Personal access tokens, yalnızca okuma izni yeterli):

```python
from getpass import getpass
token = getpass("GitHub token: ")
!git clone -q https://{token}@github.com/CE477-Project/Chronic-Disease-Diagnosis.git
%cd Chronic-Disease-Diagnosis
import pandas as pd
df = pd.read_csv("data/merged/nhanes_2011_2023_pooled.csv.gz", low_memory=False)
```

### Yol B — Script ile (veriyi CDC'den baştan üretmek için)

```bash
pip install pandas requests pyarrow
python download_nhanes.py --out data
```

Script şunları yapar:
1. Her dönem için 20 dosyayı (toplam 100) CDC'den indirir: `data/raw/<dönem>/*.xpt` (≈ 241 MB).
2. `data/manifest.csv` yazar: her dosyanın satır ve sütun sayısı, indirme ve doküman linki. **Data Set Description için doğrudan kullanılabilir.**
3. Her dönemi `SEQN` (kişi no) üzerinden birleştirir: `data/merged/<dönem>.csv`.
4. Beş dönemi alt alta ekler: `data/merged/nhanes_2011_2023_pooled.csv` (114 MB) ve sıkıştırılmış kopyası `.csv.gz` (25 MB).
5. Her tablonun hızlı okunan bir kopyasını da yazar: `pyarrow` kuruluysa `.parquet`, değilse `.pkl`. Aynı veri; CSV'den yaklaşık 15 kat hızlı açılır.

> Repoya yalnızca `manifest.csv` ve `.csv.gz` konuyor. Ham `.xpt`, düz `.csv` (GitHub'ın 100 MB sınırını aşıyor) ve `.pkl`/`.parquet` dosyaları script ile yerelde üretilir.

> **Hangisini kullanmalı?** Excel'de göz atmak veya R kullanmak için **CSV**. Python/Colab'da analiz için **parquet/pkl** (hızlı, sütun tiplerini korur). İçerik birebir aynı.

Beklenen çıktı (6 Ekim 2026'da test edildi):

```
merged 2011-2012:  9,756 participants x 664 columns
merged 2013-2014: 10,175 participants x 718 columns
merged 2015-2016:  9,971 participants x 723 columns
merged 2017-2020: 15,560 participants x 535 columns
merged 2021-2023: 11,933 participants x 405 columns
POOLED 2011-2023: 57,395 participants x 879 columns   (877 değişken + SEQN + cycle)
```

Manifest'te "not available" görünen 5 satır **normal**: tansiyon dosyası her dönemde ya `BPX` ya `BPXO` olarak var, ikisi birden yok.

### Yol C — Elle, siteden

1. Bileşen ve döneme göre listeyi açın:
   - Demografi: https://wwwn.cdc.gov/nchs/nhanes/search/datapage.aspx?Component=Demographics&CycleBeginYear=2011
   - Muayene: `...Component=Examination&CycleBeginYear=2015`
   - Laboratuvar: `...Component=Laboratory&Cycle=2021-2023`
   - Anket: `...Component=Questionnaire&Cycle=2017-2020`
   - Beslenme: `...Component=Dietary&CycleBeginYear=2013`
2. Tabloda dosyayı bulun (örn. "Glycohemoglobin" → `GHB_L`).
3. "Data File" sütunundaki **XPT** linkiyle indirin; "Doc File" linki değişken açıklamaları.
4. Python'da okuyun: `pd.read_sas("GHB_L.xpt", format="xport")`

> Dönem başına 20 dosya × 5 dönem = 100 dosya (tansiyon her dönemde ya `BPX` ya `BPXO`). Elle indirmek mümkün ama yavaş ve hata riski yüksek. Script önerilir.

## 5. Okurken dikkat edilecekler

- **Birleştirme anahtarı `SEQN`.** Her dönemde benzersiz. Dönemler alt alta eklendiğinde de çakışmıyor.
- **Satır sayıları dosyadan dosyaya farklı.** `DEMO` herkesi içerir; laboratuvar dosyaları yalnızca muayene olanları, `GLU` yalnızca aç gelen alt örneklemi. Bu yüzden birleştirmede **`DEMO`'ya left join** yapılır.
- **Özel kodlar:** 7/9, 77/99, 777/999, 7777/9999 = "bilmiyorum / cevap yok". Analizden önce `NaN` yapılmalı. 88 bazı sorularda "hiç" anlamına gelir; doküman sayfasından kontrol edin.
- **Tasarım gereği boşluk (skip pattern):** Örneğin `SMQ040` ("şu an içiyor musunuz?") yalnızca `SMQ020`'ye "evet" diyenlere sorulur. Boş olması eksik veri değildir.
- **Lab dosyalarında ortak ağırlık sütunu** (`WTPH2YR` vb.) var. Doğrudan merge edilirse sütunlar çakışır; script bunu hallediyor (dosyalardaki değerleri birleştirir, çelişki varsa durur).
- **"Sıfır" tuzağı:** SAS XPT formatı bazı 0 değerlerini `5.397605e-79` olarak saklıyor (≈850 bin hücre). `x == 0` karşılaştırması bu yüzden yanlış sonuç verir. Script bu değerleri 0'a çeviriyor; ham `.xpt`'yi kendiniz okursanız aynı düzeltmeyi yapın.
- **Örneklem ağırlıkları:** ABD geneli için oran raporlanacaksa `WTMEC2YR` (2017–20'de `WTMECPRP`). Model eğitimi için şart değil; raporda "unweighted" diye belirtin.

## Doğrulama

`python validate_nhanes.py --data data` şunları test eder (önce `download_nhanes.py` çalıştırılmış olmalı; ham `.xpt` dosyaları gerekir):
1. 100 dosyadaki **3.007 değişkenin her birini** CDC'nin doküman sayfalarındaki resmî sayımlarla karşılaştırır.
2. Birleştirmede kişi kaybı veya tekrarı olmadığını kontrol eder.
3. CSV ve `.csv.gz` dosyalarının ikili (pkl/parquet) kopyayla birebir aynı olduğunu doğrular.
4. "Sıfır" tuzağının düzeltildiğini kontrol eder.
5. Doküman sayfasında sayım tablosu olmayan 30 değişkeni (`BMX_G` ve `ALB_CR_G`) iç tutarlılıkla kontrol eder: BMI = kilo / boy², ACR = albümin / kreatinin × 100, SI birimli sütunlar = dönüştürülmüş değerler.

Bilinen tek fark: `SMQ_G`'deki 3 sigara markası değişkeni (katran, nikotin, CO). CDC'nin sunduğu veri dosyasında 825 dolu değer var, aynı dosyanın doküman sayfası ise 966 diyor (sayfada "Last Revised: May 2015" yazıyor; farkın nedeni belgelenmemiş). Fark CDC'nin kendi dosyasıyla kendi dokümanı arasında; bu değişkenler projede kullanılmıyor.

## 6. Data Set Description için hazır sayılar (20+ yaş, ağırlıksız)

| | Değer |
|---|---|
| Toplam katılımcı | 57,395 |
| 20+ yaş yetişkin | 34,089 (muayene olmuş: 30,989) |
| HbA1c ölçülmüş yetişkin | 29,461 |
| Ham değişken (birleşim) | 877 |
| Diyabet (HbA1c ≥ 6.5 veya açlık şekeri ≥ 126 veya teşhis) | %18.7 → bunların %23.9'u teşhissiz |
| Prediyabet (HbA1c 5.7–6.4) | %24.2 |
| Böbrek hastalığı (eGFR < 60 veya ACR ≥ 30) | %17.5 → bunların %86.5'i habersiz |
| Yaş ortalaması / kadın oranı | 50.7 (SS 17.8) / %52.4 |
| Temel değişkenlerde eksik hücre | %7.1 |

> Bu sayıları kendi kodunuzla yeniden üretin; rapora sizin ürettiğiniz sayılar girmeli.

## 7. Kaynak gösterme

> Centers for Disease Control and Prevention (CDC), National Center for Health Statistics (NCHS). National Health and Nutrition Examination Survey Data, 2011–2023. Hyattsville, MD: U.S. Department of Health and Human Services. https://wwwn.cdc.gov/nchs/nhanes/ (accessed 6 October 2026).
