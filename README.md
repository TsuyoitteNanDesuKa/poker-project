# Poker Egitim Masasi

Tek oyunculu bir poker uygulamasi: masada siz varsiniz, karsi koltukta bir **AI ajanı**.
Amac sadece oynamak degil; her hamlenin **hangi yaklasima gore** yapildigini gormek.

Uygulama ayni zamanda bir **test laboratuvaridir**: ISTQB CTFL ve ISTQB AI Testing
mufredatindaki teknikler (metamorfik test, kombinatoryal test, karar tablosu, durum
gecis testi, istatistiksel oracle) gercek kod uzerinde uygulanmistir.

---

## Neler var?

| Ozellik | Aciklama |
| --- | --- |
| Oynanabilir masa | **Texas Hold'em** (asil), Kuhn ve Leduc poker; tarayicida, kurulum gerektirmeyen arayuz |
| 12 AI ajan secenegi | Rastgele, 3 kural profili, rakip modelleme, bandit, **equity/pot odds**, minimax, MCTS/IS-MCTS, CFR/Epsilon-Nash |
| Koc paneli | Ayni duruma yaklasimlarin onerisi + kazanma sansi + pot odds + tavsiye |
| Gerekce akisi | Rakibin her hamlesinin arkasindaki hesaplama, Turkce |
| Kiyaslama | Iki ajan cok el oynar; el basi getiri + %95 guven araligi + anlamlilik karari |
| **Simulasyon** | 4 ajan round-robin ligde oynar; **sabit** ya da **adaptif** strateji; adaptasyon izi |
| Test paketi | Metamorfik, kombinatoryal, Hypothesis, API ve ajan davranis testleri |

---

## Hizli baslangic

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

python run.py          # http://127.0.0.1:8000
pytest                 # tum testler
pytest --cov=poker     # kapsam raporu
```

`run.py` once CFR stratejilerini egitir (~5 sn, tek seferlik), sonra sunucuyu acar.
Egitimi atlamak icin: `python run.py --no-warmup`.

---

## Nasil kullanilir?

1. **Varyant** (varsayilan: Texas Hold'em) ve **Rakip** secip *Yeni Oyun*'a basin.
2. Siraniz geldiginde aksiyon butonlari cikar (Pas / Bahis / Gör / Yukselt / Cekil).
3. **Koc'a Sor** ile ayni duruma farkli yaklasimlarin nasil baktigini gorun.
4. El bitince rakip kartlari acilir, en iyi eller yazilir; *Sonraki El* ile devam edin.
5. **Kiyaslama** sekmesinde iki ajani cok elli bir macla karsilastirin.
6. **Simulasyon** sekmesinde dort ajani lige sokun (asagida).

### Simulasyon modu

Dort ajan secilir, belirlenen sayida el oynanir:

- **Round-robin lig**: her ajan diger ucuyle ayri ayri eslesir (6 eslesme), koltuklar
  el bazinda degisir. Her ajan esit sayida el oynar. (Motor heads-up oldugu icin
  4'lu masa yerine lig secildi; bkz. ROADMAP D11.)
- **Sabit strateji**: tuner parametreleri degismez; online ogrenme ajanlari dondurulur.
- **Adaptif strateji**: tuner ajanlari kendi net sonucunu gozlemler, pencere (varsayilan 8 el)
  dolunca parametrelerini gunceller. Her degisiklik *hangi elde, hangi parametre, neden*
  diye kaydedilir.
- **Rakip modelleyen** rakibin aksiyon frekanslarini izler.
- **Bandit ajanı** UCB ile her rakibe karsi ayri profil istatistikleri tutar; sabit modda
  dengeli profil kullanir, adaptif modda secimlerini el sonu getirisiyle gunceller.

| Ajan | Ayarlanan parametre |
| --- | --- |
| Kural tabanli | saldirganlik, cagri esigi |
| Equity | bahis esigi, yukseltme marji |
| MCTS | kesif sabiti (UCT) |
| Rastgele | bahis egilimi |
| Rakip modelleyen | rakip aksiyon frekanslari (yalniz adaptif modda) |
| Bandit | strateji profili secimi (UCB; rakip basina) |
| Minimax, CFR, IS-MCTS ve epsilon karisimi | tuner knob'u yok |

**Yontem:** (1+1) tepe tirmanisi + adim sondurme + anlamlilik kapisi. Dusus,
`z x standart hata`dan kucukse gurultu sayilir ve yon degistirilmez.

> **Durustluk notu.** Poker cok gurultuludur (tek el sapmasi ~1.4 fis). Olcumde
> (Kuhn, 12 tohum x 120 el/eslesme) adaptif ve sabit mod arasindaki fark **hicbir ajan
> icin istatistiksel olarak anlamli cikmadi** (|fark| < 2 SE; bu eski tuner ajanlarini
> kapsayan olcumdur). Asagidaki cok tohumlu yeni ajan olcumu de adaptif ve sabit
> modlari karsilastirmadigi icin "adaptif daha iyi" sonucunu desteklemez.

### Cok tohumlu ajan kiyaslamasi

Varsayilan deney, yeni ajanlari Kuhn'da rastgele ve kural tabanli rakibe karsi
bagimsiz tohumlarla olcer. Her tohumda ajanlar yeniden kurulur, koltuklar el
bazinda degisir ve cikti JSON'dur:

```powershell
python -m poker.match.benchmark --hands 200 --seeds 0 1 2 3 4 5 6 7 --search-iterations 120
```

`--agents`, `--opponents`, `--variant`, `--hands`, `--seeds` ve
`--search-iterations` ile deney degistirilebilir. El sayisi cift, tohumlar en az iki
ve birbirinden farkli olmalidir. Hold'em'de `--agents` ile epsilon-Nash icermeyen bir
liste secilmelidir; CFR tabanli ajanlar Hold'em'de desteklenmez.

Yukaridaki komutun Kuhn sonucu (8 tohum x 200 el/eslesme, IS-MCTS 120 iterasyon):

| Ajan | Rastgeleye karsi getiri/el [%95 GA] | Kural tabanliya karsi getiri/el [%95 GA] |
| --- | --- | --- |
| Siki-pasif | -0.200 [-0.281, -0.119] | -0.101 [-0.152, -0.050] |
| Gevsek-agresif | +0.273 [+0.210, +0.336] | -0.086 [-0.137, -0.035] |
| Epsilon-Nash | +0.138 [+0.087, +0.188] | -0.024 [-0.086, +0.039] |
| Rakip modelleyen | +0.153 [+0.096, +0.210] | +0.044 [-0.026, +0.114] |
| IS-MCTS | +0.217 [+0.139, +0.295] | -0.083 [-0.164, -0.002] |
| Bandit | +0.173 [+0.083, +0.262] | -0.032 [-0.106, +0.042] |

Araliklar bagimsiz tohumlarin ortalama getirilerinden normal yaklasimla hesaplanir;
yalnizca sekiz tohum ve birden fazla karsilastirma oldugu icin ozellikle sifira yakin
sonuclar kesin kanit degildir. Ajanlarin gucunu birbirine gore ya da adaptasyonun
faydasini bu tablodan cikarmayin: bunlar ayri karsilastirmalar gerektirir. Sonuclar
yalnizca belirtilen Kuhn kosullari ve rakipleri icindir.

### Texas Hold'em akisi

```
Preflop   : 2 ozel kart · SB 1 / BB 2 zorunlu · SB ilk konusur
Flop      : +3 ortak kart · BB ilk konusur · bahis 2
Turn      : +1 ortak kart · bahis 4
River     : +1 ortak kart · bahis 4
Showdown  : 2 ozel + 5 ortak karttan en iyi 5'li el kazanir
```

Her tur basina 1 bahis + 3 yukseltme (limit). BB preflop'ta opsiyonunu kullanabilir.

---

## Ajanlar

| Ajan | Nasil karar verir? | Eksik bilgiye saygi |
| --- | --- | --- |
| Rastgele | Yasal aksiyonlardan esit olasilikla secer | - |
| Kural tabanli | El gucu esikleri (dengeli, siki-pasif veya gevsek-agresif profil) | Evet |
| Equity / pot odds | Kazanma sansini tahmin eder, pot odds ile karsilastirir | Evet |
| Rakip modelleyen | Gozlenen fold ve bet/raise oranlarina gore esikleri ayarlar | Evet |
| Bandit | UCB ile profilleri rakip basina dener ve secimini ogrenerek yapar | Evet |
| Minimax | Alfa-beta budamali, rakibin elini de gorur | **Hayir** (ust sinir) |
| MCTS | Her simulasyonda gizli kartlari yeniden ornekler, UCT ile arar | Evet |
| IS-MCTS | Ayni bilgi kumesindeki arama istatistiklerini paylasir | Evet |
| CFR / Epsilon-Nash | CFR dengesi veya kontrollu uniform karisim | Evet |

Epsilon-Nash'taki `epsilon`, uniform aksiyon karisiminin agirligidir; tek basina
denge garantisi vermez. Kuhn/Leduc icin `/api/exploitability`, CFR karisiminin
NashConv olcumunu ve oyun degerini raporlar.

Hangi varyantta hangi ajan?

| Varyant | Sunulan ajanlar |
| --- | --- |
| Kuhn / Leduc | Tum ajanlar: profil cesitleri, rakip modelleme, bandit, Equity, Minimax, MCTS/IS-MCTS, CFR ve Epsilon-Nash |
| Texas Hold'em | Random, heuristic profilleri, rakip modelleme, bandit, Equity, MCTS ve IS-MCTS |

Texas Hold'em'de minimax, CFR ve Epsilon-Nash sunulmaz: minimax'ta tam agac cok buyuk,
CFR'de bilgi kumesi sayisi patlar. Bunlari sunmak yaniltici sonuc verirdi.

**Neden minimax adil degil?** Poker eksik bilgi oyunudur; minimax rakibin kartini
bildigini varsayar. Bu yuzden onu "teorik ust sinir" olarak kullaniyoruz, gercek
rakip olarak degil. Ogrenilecek asil nokta: eksik bilgide **tek dogru hamle yoktur**,
dengeli bir karisim vardir.

CFR ajaninin dogrulugu bir **test oracle** ile kanitlanir: Kuhn pokerin bilinen oyun
degeri `-1/18 ≈ -0.0556`'dir ve CFR profili buna yakinsar (`tests/test_agents.py`).

---

## Proje yapisi

```
src/poker/
  core/        kart modeli, limit poker motoru, el degerlendirici, oyun tanimlari
    cards.py     Card, Deck, ranklar, Leduc el kategorisi
    actions.py   Action (fold/check/call/bet/raise)
    engine.py    degismez durum, saf gecisler, blindlar, sokaklar, pot muhasebesi
    hand_eval.py 7 karttan en iyi 5'li el (Texas Hold'em)
    equity.py    Monte Carlo kazanma olasiligi
    games.py     KUHN, LEDUC ve HOLDEM kural setleri
  agents/      random, heuristic profilleri, rakip modeli, bandit, equity,
               minimax, MCTS/IS-MCTS, CFR/Epsilon-Nash
  explain/     koc: equity, pot odds, yaklasim karsilastirmasi, Turkce gerekce
  match/       el oynatma, cok tohumlu kiyas, %95 guven araligi, kesin profil degeri
  api/         FastAPI uclari + static/ (index.html, app.js, style.css)
tests/         kart, motor, oyunlar, el degerlendirme, ozellik/metamorfik,
               kombinatoryal, ajanlar, kiyaslama, koc, simulasyon ve API
run.py         gelistirme sunucusu
```

---

## Test stratejisi (ozet)

| Teknik | Nerede uygulandi |
| --- | --- |
| Sinir degeri / denklik sinifi | `tests/test_cards.py` (rank sinirlari, gecersiz girdiler) |
| Karar tablosu | `tests/test_combinatorial.py` (borc x yukseltme hakki) |
| Durum gecis testi | `tests/test_engine.py`, tum agac dolasimi |
| Metamorfik test | `tests/test_metamorphic.py` (7 iliski: MR1..MR7) |
| Ozellik tabanli test | `tests/test_properties.py` (uretilen yasal/yasak hamleler, kart permutasyonu) |
| Kombinatoryal (pairwise) | `tests/test_combinatorial.py` (ajan parametre kafesi) |
| Istatistiksel oracle | `tests/test_agents.py` (guven araligi, anlamlilik) |
| Kesin oracle | `profile_value` ile Kuhn oyun degeri karsilastirmasi |
| Sozlesme / API testi | `tests/test_api.py` |

Ayrintili plan, olcum hedefleri ve fazlar icin: **[ROADMAP.md](ROADMAP.md)**

---

## Sinirlar

- Gercek parayla oynanmaz; tum fişler egitim amaclidir.
- Texas Hold'em **heads-up limit** olarak uygulanmistir (no-limit degil).
- Oturumlar bellekte tutulur; sunucu yeniden baslarsa skorlar sifirlanir.
- Tek oyunculu: masa basina 1 insan + 1 AI. Coklu oyuncu yol haritasinda.
