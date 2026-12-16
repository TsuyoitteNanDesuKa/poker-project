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
| Oynanabilir masa | **4 kisilik Texas Hold'em**: 1 insan + 3 AI, tarayicida |
| 10 AI ajan secenegi | Rastgele, 3 kural profili, rakip modelleme, bandit, baglamsal bandit, **equity/pot odds**, MCTS ve IS-MCTS |
| Koc paneli | Ayni duruma yaklasimlarin onerisi + kazanma sansi + pot odds + tavsiye |
| Gerekce akisi | Rakibin her hamlesinin arkasindaki hesaplama, Ingilizce |
| Oturum kaliciligi | Masa, skorlar ve ajanlarin ogrenme durumu SQLite ile saklanir |
| Kiyaslama | Iki ajan cok el oynar; el basi getiri + %95 guven araligi + anlamlilik karari |
| **Simulasyon** | 4 adaptif AI ayni masada oynar; adaptasyon izi |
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
mutmut run             # core kodu icin mutasyon testi
mutmut results         # hayatta kalan mutasyonlari listele
mutmut browse          # mutasyon sonuclarini incele
```

`run.py` sunucuyu CFR on egitimi yapmadan acar.

Oyun oturumlari varsayilan olarak sunucunun calisma dizinindeki `db.sqlite3`
dosyasinda saklanir. Baska bir konum icin sunucuyu baslatmadan once
`$env:POKER_DB_PATH = "C:\poker-data\sessions.sqlite3"` ayarlayin; ust dizin
mevcut olmalidir. Ana sayfadaki **Continue game** ayni tarayicida son acilan
oyuna doner; baska bir oyuna baslamak bu tarayicinin devam baglantisini
degistirir, eski kaydi veritabanindan silmez. Veritabani tum kartlari ve ajan
durumunu icerir: dosyayi guvenli tutun ve uygulamayi yalnizca guvenilir yerel
ortamda kullanin. Bu ozellik hesap, paylasilan skor tablosu veya kimlik
dogrulama saglamaz.

Mutation testing ayari `src/poker/core/` kapsamindadir. Ilk calistirma uzun
surebilir; mutmut ara sonuclari `.mutmut-cache/` icinde saklar ve sonraki
calistirmalarda kaldigi yerden devam eder. `mutmut browse` ile hayatta kalan
mutantlari inceleyip ilgili testleri guclendirin.

Ilk tam kosu (`mutmut` 3.9.0, `src/poker/core/`): 971 mutantin 538'i testlerce
olduruldu, 307'si hayatta kaldi, 125'i supheli, 1'i testsiz kaldi. Supheli
sonuclar standart mutasyon skoruna dahil edilmez; ayrica incelenmelidir. Kosu,
A-3-4-5 dizisini yanlislikla straight sayabilecek bir mutasyonu ortaya cikardi;
regresyon testi eklendi ve ilgili mutant yeniden kosuda olduruldu.

`mutmut==3.10.0` ile yapilan sonraki tam taramada (kaynak snapshot'i
`de59cd9`, [GitHub Actions](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49627256710))
971 mutantin 729'u olduruldu, 241'i hayatta kaldi ve 1'i testsiz kaldi
(basit `hand_category` accessor'u). Survivor'larin 158'i `engine`, 47'si
`hand_eval`, 15'i `cards`, 10'u `equity`, 9'u `actions`, 2'si `games`
modulundeydi. `engine` grubunda 55 `describe` sunum mutasyonu ve 54
`PokerRules.__post_init__` yapilandirma mutasyonu bulunuyordu; bu dagilim
yalnizca ilk risk triage'idir, her mutantin semantik siniflandirmasi degildir.
Tarama, `6fa6632` commit'indeki son yuksek risk regresyon testlerinden once
alinmistir; 3.9.0 kosusuyla veya sonradan eklenen testlerle dogrudan skor
karsilastirmasi olarak kullanilmamalidir.

River equity icin dort oyunculu kesin beraberlik ve galibiyet testleri
eklendikten sonra onceki dort secilmis mutant yeniden calistirildi ve
tamami olduruldu: [Linux CI sonucu](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49372364183).
Bu 4/4 sonucu tum cekirdegin mutasyon skoru degildir; onceki hayatta kalan,
supheli ve testsiz mutantlarin kalan kismi henuz yeniden sinanmamistir.
Hedefli [mutation workflow](.github/workflows/mutation.yml) yalniz ilgili
dosyalar degistiginde veya elle calisir; ozet ve artifact raporlar, mutasyon
skoru icin gecis esigi uygulamaz. Olculen ilk basarili is 2 dakika 35 saniye
surmustur. `mutmut` calistirmak icin Linux onerilir.

Ilk incelemede 55-58 numarali river equity mutantlari gercek hesaplama testi
acigi olarak; `returns` 3-5 ve `apply` 3-4 numarali mutantlar hata mesaji
degisiklikleri olarak siniflandirildi. `returns` 25-27 savunma dalinin mesajini
degistirir; equity 21, 25, 27 ve 28 river optimizasyonunu kapatir ve islevsel
esdegerlikleri/performans etkileri ayrica dogrulanmalidir. `starting_bets`
1, 3 ve 6 mutantlari ise varsayilan button ve blind olmayan oyunlarda
baslangic bahislerini degistiriyordu; bu kurallar dogrudan test ediliyor.
Numaralar mutmut 3.10.0 ve ilgili kaynak surumu icindir.

Ardindan ayni tarihsel cache'deki `estimate_equity` mutant 10, saglanan seed'i
yoksayip sistem rastgeleligine geciyordu; mutant 2 varsayilan seed'i 0'dan 1'e
ceviriyordu. Ornekleyiciye hem varsayilan hem acik seed'in iletilmesini
dogruladik. Sinir testleri de `samples=0`'in reddini ve `samples=1`'in
gecerliligini korur. Deste rank dagilimlari, draw sinirlari, varsayilan RNG,
gecersiz button araligi, Hold'em/ante baslangic bahisleri ve PokerRules
yapilandirma sinirlari icin onceki **38 secilmis davranissal mutantin** tamami
olduruldu ([kosu](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49624654186)).
Sonraki yuksek risk regresyonlari, Hold'em ornekleyicisinin yalniz gereken
kadar kart cekmesini ve bilgi kumesinin rakip kartlarini gizlerken acilmis
board'u yansitmasini dogrular. Guncel hedefli CI, **69 secilmis davranissal
mutantin tamamini** oldurmustur ([kosu](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49872541275)).
Dort semantik olarak esdeger mutant zorunlu secimin disindadir: bes kartlik
`evaluate_five`'ta bulunamayacak kicker'lari isteyen iki slice degisikligi;
Leduc'te tek public kart nedeniyle hic kullanilmayan bir ayirici; ve aksiyon
kodlari arasina ayirici koysa da bilgi kumesi gruplamasini degistirmeyen bir
kodlama degisikligi. Hedefli sonuc, tum 971 mutantin tekrar calistirildigi veya
kalan survivor havuzunun tamamen siniflandirildigi anlamina gelmez.

---

## Nasil kullanilir?

1. Uc AI koltugu icin ajanlari secip *Yeni Oyun*'a basin; oyun Texas Hold'em'dir.
2. Siraniz geldiginde aksiyon butonlari cikar (Pas / Bahis / Gör / Yukselt / Cekil).
3. **Koc'a Sor** ile ayni duruma farkli yaklasimlarin nasil baktigini gorun.
4. El bitince tum kartlar acilir, kazanan el(ler) yazilir; *Sonraki El* ile devam edin.
5. **Kiyaslama** sekmesinde iki ajani, iki rastgele AI'nin de bulundugu 4 kisilik masada karsilastirin.
6. **Simulasyon** sekmesinde dort AI'yi ayni masada oynatin (asagida).

### Simulasyon modu

Dort ajan ayni masada belirlenen sayida el oynar:

- **4 kisilik masa**: her elde button bir sonraki koltuga ilerler; blinds ve aksiyon
  sirasi button'a gore yeniden hesaplanir. Her ajan ayni masada, her elde oynar.
- **Adaptif strateji**: tuner ajanlari kendi net sonucunu gozlemler, pencere (varsayilan 8 el)
  dolunca parametrelerini gunceller. Her degisiklik *hangi elde, hangi parametre, neden*
  diye kaydedilir.
- **Rakip modelleyen** masadaki AI koltuklarinin aksiyon frekanslarini izler.
- **Bandit ajanı** UCB ile masa basina profil istatistikleri tutar ve secimlerini
  el sonu getirisiyle gunceller.

Insanli masada ve arayuzdeki kiyaslamada da ajanlar adaptiftir. Insanli
masada tuner durumu oturumla birlikte saklanir; eski oturumlar tuner olmadan
yuklenirse adaptasyon yeni gozlemlerle baslar. Simulasyon API'sinde `mode`
belirtilmezse `adaptive` kullanilir; kaldirilan `fixed` degeri reddedilir.
Rastgele ajan adaptif akislarin baslangicinda 0.35 bahis egilimi kullanir;
kartlari hesaba katmaz, ancak artik esit olasilikli sabit bir baseline degildir.

| Ajan | Ayarlanan parametre |
| --- | --- |
| Kural tabanli profiller | saldirganlik, cagri esigi |
| Equity | bahis esigi, yukseltme marji |
| MCTS / IS-MCTS | kesif sabiti (UCT) |
| Rastgele | bahis egilimi |
| Rakip modelleyen | birlesik aksiyon frekanslari ve kural profili parametreleri |
| Bandit | strateji profili secimi (UCB; masa basina) |

**Yontem:** (1+1) tepe tirmanisi + adim sondurme + anlamlilik kapisi. Dusus,
`z x standart hata`dan kucukse gurultu sayilir ve yon degistirilmez.

> **Durustluk notu.** Poker cok gurultuludur. Olcumde
> (Kuhn, 12 tohum x 120 el/eslesme) adaptif ve sabit mod arasindaki fark **hicbir ajan
> icin istatistiksel olarak anlamli cikmadi** (|fark| < 2 SE; bu eski tuner ajanlarini
> kapsayan olcumdur). Asagidaki cok tohumlu yeni ajan olcumu de adaptif ve sabit
> modlari karsilastirmadigi icin "adaptif daha iyi" sonucunu desteklemez.

### Cok tohumlu ajan kiyaslamasi (arastirma)

Varsayilan deney, yeni ajanlari Kuhn'da rastgele ve kural tabanli rakibe karsi
bagimsiz tohumlarla olcer. Her tohumda ajanlar yeniden kurulur, koltuklar el
bazinda degisir ve cikti JSON'dur. Ayarlanabilir ajanlarda tuner etkindir;
Kuhn ve Leduc'taki denge ajanlari adaptif olmayabilir.

```powershell
python -m poker.match.benchmark --hands 200 --seeds 0 1 2 3 4 5 6 7 --search-iterations 120
```

`--agents`, `--opponents`, `--variant`, `--hands`, `--seeds` ve
`--search-iterations` ile deney degistirilebilir. El sayisi cift, tohumlar en az iki
ve birbirinden farkli olmalidir. Hold'em'de `--agents` ile epsilon-Nash icermeyen bir
liste secilmelidir; CFR tabanli ajanlar Hold'em'de desteklenmez.

Eski tuner uygulamasiyla alinmis Kuhn sonucu (8 tohum x 200 el/eslesme,
IS-MCTS 120 iterasyon). Komut artik tum ayarlanabilir ajanlarda tuneri
etkinlestirdiginden bu tarihsel tabloyu birebir yeniden uretmez:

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

Kuhn ve Leduc yalnizca ic arastirma ve test altyapisinda bulunur; web arayuzunde
ve API'de secilemez. Bu deney sonuclari Hold'em performansini gostermez.

### Eslesmis Hold'em deney duzenegi

Faz 4 icin `poker.match.experiment`, dagitimlari once JSON planina kaydeder ve
ayni plani farkli kod surumlerinde calistirir. Her 96 elde 24 rol-koltuk
permutasyonunun her biri dort button konumunda birer kez gorulur; button her
elde ilerler. Her el/rol icin bagimsiz ajan RNG akisi kullanilir. Her tohum ve
rakip karmasinda ajanlar ve adaptasyon durumlari yeniden baslatilir.

Ornek (PowerShell; iki ayri karmayla, nihai esik icin 50 test tohumu):

```powershell
python -m poker.match.experiment plan --development-seeds (0..49) --test-seeds (1000..1049) --hands 1056 --opponents random heuristic tight_passive --opponents loose_aggressive opponent_model bandit --output plan.json
python -m poker.match.experiment run --plan plan.json --split test --agent mcts --label baseline --output baseline.json
# Yeni ajan surumunde ayni plan ve butceyle:
python -m poker.match.experiment run --plan plan.json --split test --agent mcts --label candidate --output candidate.json
python -m poker.match.experiment compare --baseline baseline.json --candidate candidate.json --output comparison.json
```

Plani ve baseline sonucunu surum degisikliginden once saklayin; her iki surumde
bu deney modulunun ayni sozlesmesi bulunmalidir. Once `development` tohumlariyla
gelistirip secimi sabitleyin, `test` tohumlarini yalniz nihai degerlendirmede
kullanin. Kucuk denemelerde `--hands 96` ve her grupta iki tohum kullanilabilir;
bunlar kabul kaniti degildir. Her karma sirali uc ayri rol belirtir; tekrar
edilen ajan tipleri de ayri orneklerdir.

Sonuclar plan ozeti, kaynak commit/degisiklik ve Python kodu ozeti, Python/ortam,
butce, her tohumdaki getiri, sifir toplam, pozisyon sayimlari ve karar suresi
bilgilerini icerir. Karsilastirma eslesmis tohum ortalamalarinin varyans ve
normal yaklasimli %95 GA'sini, karma bazinda sonuclari ve karar maliyetlerini
raporlar. Yalniz ayni ajan anahtari, test grubu, en az 50 tohum ve en az 1000 el ile Faz 4
esikleri degerlendirilir. 1056, 1000'i asan ilk tam 96 ellik blok sayisidir.
GA'lar coklu karsilastirmaya gore duzeltilmez; ozellikle az tohumda normal
yaklasim ve genellenebilirlik sinirlidir. Sabit dengeli siralama zaman/sira
etkilerini ortadan kaldirmaz. Zamanlar ortamdan etkilenir.
Farkin ajana atfedilmesi icin rakip ve motor degisiklikleri de kontrol edilmelidir;
ayni seed farkli karar veya adaptasyon yollarini ayni yapmaz.

MCTS icin deneysel kural destekli rollout adayi `run --agent mcts
--mcts-rollout heuristic` ile secilir; yalniz olculen hedef ajan etkilenir.
Varsayilan `random` davranisi ve urun akislari degismez. Ayni plan ve
`--search-iterations` ile baseline ve adayi ayri kosun; iterasyon sayisi esit
olsa da rollout maliyeti farkli olabileceginden karar surelerini de raporlayin.
Eslesmis karar tekrarinda adayi `replay-decisions --agent mcts --mcts-rollout
heuristic` ile secin. [Bagimsiz kabul olcumu](docs/MCTS_ROLLOUT_ACCEPTANCE.md)
12 iterasyonlu deneyde olumlu bulundu; urun varsayilani 400 iterasyonda ve
esit gercek maliyette yeterince olculmediginden `random` olarak korunur.
Sonraki [iterasyon ve nominal sure butceli tarama](docs/MCTS_ROLLOUT_EXPLORATION.md#farkli-iterasyon-ve-nominal-sure-butceleri-gelistirme-taramasi)
400 iterasyonda guc kaniti saglamaz.

Dort oyunculu arama secimi icin `run --agent mcts
--mcts-selection-policy max_n` deneysel kipini kullanin. Bu kipte her karar
dugumu, siradaki oyuncunun kendi beklenen getirisini en yuksek yapan aksiyonu
secer; mevcut `coalition` secimi rakipleri hedef getiriyi azaltan tek taraf
gibi modeller. Varsayilan `coalition` degismez. Karsilastirmayi ayni plan,
rollout ve 400 iterasyon butcesiyle gelistirme verisinde yapin; `max_n`
sonuclari kaydedilir ve `replay-decisions --mcts-selection-policy max_n`
ile tekrar oynatilabilir.

Deneysel `run --agent mcts --mcts-time-budget-ms 10` yalniz hedef MCTS'in
her kararindaki aramayi ayni 10 ms saat butcesiyle sinirlar; bu modda
`--search-iterations` hedef ajanda kullanilmaz. Baslamis simulasyon
tamamlanir ve en az bir simulasyon yapilir, dolayisiyla gercek sure butceyi
asabilir. Kosular, tamamlanan simulasyon ve arama karari sayisini, mevcut
karar surelerini ve toplam karar suresi butceyi asan karar sayisini raporlar.
Saat ve sistem yuku nedeniyle bu kosular
deterministik degildir; karar yakalama/tekrar ve deterministik kabul icin
kullanilamaz (`insufficient`). Esit nominal butce, esit gercek CPU maliyeti
veya gecikme garantisi degildir; sure ve asimlari ayrica inceleyin.

Heuristic icin deneysel postflop call filtresi
`run --agent heuristic --heuristic-call-equity-samples 16` ile hedef ajana
uygulanir. Ajan, normal profiline gore call sececegi postflop kararinda Monte
Carlo equity tahmini pot odds'u asmiyorsa fold eder; rakip heuristic ajanlar
varsayilan davranisinda kalir. Varsayilan 0 degeri urun ve diger deney
kosullarini degistirmez. Deney ciktisinda kullanilan ornek sayisi kaydedilir;
eslesik baseline/candidate kosularinda ayni plan ve butceyi kullanin.

Ikinci bir heuristic deney knob'u `--heuristic-raise-pair 0.7` ile yalniz hedef
ajanin `raise_pair` olasiligini degistirir; rakip Heuristic ajanlar ve urun
varsayilani etkilenmez. Bu secenek tek degiskenli cift-raise adaylarini ayni
ajan anahtari ve planla karsilastirmak icindir.

`--heuristic-medium-call 0.55` ise yalniz hedef ajanin medium strength
kovasindaki call olasiligini degistirir. Rakip politikasi ve varsayilan profil
degismez; sonucu once gelistirme split'inde degerlendirin.

Farkli bir baglam hipotezi `--heuristic-price-sensitive-medium-call` ile
denenebilir: hedef heuristic, medium strength elde pot odds en fazla 0.20 ise
0.70, en az 0.40 ise 0.10 call olasiligi kullanir; aradaki fiyatlarda profilin
mevcut olasiligi korunur. Yalniz hedef ajana uygulanir ve varsayilan olarak
kapalidir; once gelistirme split'inde sinayin.

Preflop pozisyon hipotezi `--heuristic-late-position-medium-raise` ile
denenebilir: hedef heuristic'in, çift olmayan medium-strength ellerde raise
olasiligi motorun preflop aksiyon sirasindaki son yarisinda profil degerinden
0.20 yuksek olur. Diger pozisyonlar, el kovalar ve rakipler degismez; override
varsayilan olarak kapalidir.

`--heuristic-board-pair-medium-raise` postflop yalnizca en iyi eli tahtadaki
tek cift olan hedef heuristic icin `raise_pair` yerine medium aggression
olasiligini kullanir. Ozel kartla yapilan ciftler, iki cift ve daha guclu
eller degismez. Override varsayilan olarak kapalidir.

#### Back-to-back karar incelemesi

Istenirse baseline kosusunda her tohum/karmadan ilk N hedef ajan karari
`--capture-decisions 8` ile kaydedilir. Bu kayitlar **tum gizli kartlari ve RNG
durumunu** icerir; guvenilir yerel dosya olarak koruyun. Ardindan ayni kayitlar
iki surumde de tekrar oynatilir:

```powershell
python -m poker.match.experiment replay-decisions --result baseline.json --agent mcts --label baseline --output decisions-before.json
# Yeni ajan surumunde ayni baseline.json ile:
python -m poker.match.experiment replay-decisions --result baseline.json --agent mcts --label candidate --output decisions-after.json
python -m poker.match.experiment compare-decisions --baseline decisions-before.json --candidate decisions-after.json --output decision-comparison.json
```

Varsayilan `captured` modunda her kararda kaydedilmis ajan ve tuner durumu,
masa gecmisi ve RNG geri yuklenir. Iki surumun ayni ajan anahtarina ve uyumlu
durum semasina sahip olmasi gerekir; uyumsuzluk hata olarak bildirilir.
Bu tek tek kararlarin karsilastirmasidir, yeni surumun tum ogrenme yolunu
canlandirmaz. `--state-mode fresh` ile farkli ajan tipleri yeni ajan/tuner
durumlariyla incelenebilir; ogrenilmis masa durumu bu modda aktarilmaz.
Ilk N karar secimi taraflidir;
ornekler tum sokaklarin veya karar dagiliminin temsili sayilmaz. Rapor gorunen
durumu, yasal aksiyonlari ve farkli karar orneklerini sunar; tekil fark hata ya
da guc kaniti degildir ve iki surum ortak hata tasiyabilir. Farkli ajan
anahtarlariyla A/B veya back-to-back yapilabilir ama bu, ayni ajanin eski/yeni
surum kabul testi degildir ve A/B kabul durumu `insufficient` kalir.

### Texas Hold'em akisi

```
Preflop   : 4 oyuncu · 2 ozel kart kisi basi · button/SB 1, sonraki koltuk/BB 2
            · BB sonrasi ilk koltuk oynar
Flop      : +3 ortak kart · button sonrasi ilk aktif koltuk oynar · bahis 2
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
| MCTS | Her simulasyonda gizli kartlari yeniden ornekler, UCT ile arar | Evet |
| IS-MCTS | Ayni bilgi kumesindeki arama istatistiklerini paylasir | Evet |

Minimax, CFR ve Epsilon-Nash yalnizca kucuk oyunlarla ic arastirmada kullanilir;
Hold'em'de tam agac ve bilgi kumesi sayisi cok buyuk oldugu icin sunulmazlar.
Epsilon-Nash'taki `epsilon`, uniform aksiyon karisiminin agirligidir; tek basina
denge garantisi vermez. Kuhn/Leduc icin NashConv ve oyun degeri ic kodda hesaplanabilir.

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
- Texas Hold'em **4 oyunculu limit** olarak uygulanmistir; all-in/yan pot ve no-limit bahis yoktur.
- Oturumlar bellekte tutulur; sunucu yeniden baslarsa skorlar sifirlanir.
- Egitim masasinda 1 insan + 3 AI oynar; coklu insan oyuncu desteklenmez.
