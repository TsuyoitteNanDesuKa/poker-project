# AI Test Stratejisi: Poker Ajanlari

## 1. Amac ve kapsam

Bu strateji, dort kisilik limit Texas Hold'em ajanlarini ISTQB AI Testing
yaklasimlariyla test etmek ve test sonuclarini ogretici olarak gostermek icindir.
Referans: [ISTQB CT-AI Syllabus v2.0](https://istqb.org/wp-content/uploads/2026/05/ISTQB-_CTAI_Syllabus_v2.0_Release.pdf),
ozellikle bolum 2, 4, 5, 6 ve 7. Bu belge sertifika veya standarda uygunluk
iddiasi degildir.

Test nesneleri: ajan karar ve adaptasyonlari, oyun motoruyla etkilesim, koc ve
gerekce ciktilari, simulasyon/kiyaslama, oturum kaliciligi ve ilerideki veriyle
egitilmis adaylar. Urun yalnizca dort kisilik Hold'em sunar; Kuhn ve Leduc
referanslari sadece ic arastirmada kullanilir. Tek bir Hold'em kararinin tek
dogru cevabi oldugu varsayilmaz.

### Ajan envanteri

| Ajan | Temel yaklasim | Urun akislari icin uyum | Baslica risk |
| --- | --- | --- | --- |
| Random | Karttan bagimsiz rastgele secim | Bahis egilimi tuner ile degisir | Artik esit olasilikli sabit baseline degil |
| Heuristic, tight-passive, loose-aggressive | El gucu ve olasilikli kurallar | Profil parametreleri tuner ile degisir | Sinirlar, gecerli olasiliklar ve rakip karmasina duyarlilik |
| Opponent model | Kural profili ve koltuk bazli gozlenen aksiyonlar | Mevcut turdaki son agresif rakibin profili; eski gozlemler icin `table` yedegi | Koltuk/ajan kimligi ayni degil; son agresor secimi her senaryoda dogru stratejik hedef olmayabilir |
| Bandit | UCB ile kural profili secimi | El getirileri profil secimini etkiler | Gurultulu odul, az gozlem ve masa bazli model |
| Contextual bandit | UCB ile konum ve bahis turu baglaminda profil secimi | Her gorulen baglam el basi getiriyi kendi secili koluna kaydeder | Az veri, baglamlar arasinda korelasyon ve kucuk kesif pilotunun performans kaniti olmamasi |
| Equity | Ornekleme ve pot odds | Bahis esigi ve yukseltme marji ayarlanir | Ornekleme belirsizligi ve karar suresi |
| MCTS, IS-MCTS | Eksik bilgide ornekleme tabanli arama | Kesif sabiti ayarlanir | Gizli bilgi sizintisi, arama kalitesi ve karar suresi |
| Minimax, CFR, epsilon-Nash | Kucuk oyun arastirma referanslari | Hold'em katalogunda yok | Hold'em icin kesin oracle gibi yorumlanmalari |

Bu envanter [ajan katalogu](../src/poker/agents/__init__.py),
[tuner](../src/poker/agents/tuning.py) ve
[mac kosucusuna](../src/poker/match/runner.py) dayanir. Ajanlar tam oyun
durumunu alir; gizli bilgiyi kullanmamaktan ajan sorumludur
([BaseAgent](../src/poker/agents/base.py)). Dolayisiyla veri siniri onemli bir
test riskidir; arayuz tek basina bunu garanti etmez.

## 2. Test seviyeleri ve yontem

| Seviye | Test nesnesi | Yaklasim |
| --- | --- | --- |
| Bilesen | Ajan, tuner, motor, aciklama | Birim, sinir, sozlesme, ozellik ve metamorfik test |
| Bilesen entegrasyonu | Ajan-motor, adaptasyon-oturum, gozlem akisi | Kontrollu el, kayit/yukleme ve yeniden oynatma |
| Sistem | Dort kisilik masa, simulasyon ve API | Yasal aksiyon, gizli bilgi, skor, adaptasyon ve hata akislarini test et |
| Kabul/arastirma | Ajanin temsil edilen rakip karmalarindaki davranisi | Bagimsiz tohum, eslesmis A/B, guven araligi ve kaynak olcumu |
| ML'ye ozel | Sentetik egitim verisi, pipeline ve egitilmis model | Veri kalitesi/sizintisi, model metrikleri, genelleme ve marginal drift taramasi; paketleme/rollback dagitim testleri sonraki maddede |

Model ve girdi verisi testleri egitilmis bir aday uretilince uygulanir.
Mevcut kural/arama ajanlarini siniflandirici veya sinir agi gibi degerlendirmek
dogru degildir. Tahmini equity icin hata olcumu, siniflandirma metriklerinden
ayri planlanmalidir.

## 3. Risk, kabul ve kanit matrisi

Sorumlu roller kisi atamasi degil is sahipligidir: **Ajan gelistirici** ajan
ve adaptasyonu; **Test sorumlusu** senaryo, oracle ve kanitlari; **Uygulama
gelistiricisi** API, kalicilik ve arayuzu; **Deney sorumlusu** deney tasarimi
ve analizi sahiplenir. Roller ayni katki saglayici tarafindan ustlenilebilir.
Risk onceligi bu egitim uygulamasinin etkisi ve olasiligi icin gorelidir.
Esikler test hedefidir; mevcut sistemin bunlari sagladigi anlamina gelmez.

| ID / oncelik | Risk ve sorumlu | Test teknigi ve oracle | Kabul esigi | Mevcut kanit / durum |
| --- | --- | --- | --- | --- |
| R1 / yuksek | Yasal olmayan aksiyon veya yanlis skor; ajan gelistirici + test sorumlusu | Sozlesme, durum gecisi; motorun yasal aksiyon kumesi ve sifir toplam | Test edilen her karar yasal; her terminal elde getiriler toplami 0, tolerans 1e-8 | [Hold'em ajan testi](../tests/test_agents.py) uc tohum ve sinirli gecmis kullanir; [motor testleri](../tests/test_holdem.py) kapsami sinirli. Daha genis adaptasyon sonrasi kapsam planli |
| R2 / yuksek | Gizli kartlar karari veya erken arayuz ciktisini etkiler; ajan + uygulama gelistiricisi | Ayni gorunur bilgi ve ajan durumu, ayni RNG ile yalniz gizli kartlari degistir; API'de el bitmeden gorunurlugu denetle | Test edilen her eslenik durumda karar ayni; terminal olmayan gorunum rakip kartlarini aciklamaz | [Adaptif ajan testleri](../tests/test_adaptive_agents.py) dokuz ajanda dort sokak ve iki RNG tohumu ornekler; [API testi](../tests/test_api.py) kontrollu dort sokakta gorunurlugu denetler. Kapsam tum kart ve gecmisleri kapsamaz |
| R3 / yuksek | Online adaptasyon sinir disina cikar, yanlis zamanda veya tutarsiz guncellenir; ajan gelistirici | Kontrollu odul/aksiyon dizileri, sinir ve durum gecisi; tuner ve ajan sozlesmesi | Pencere dolmadan tuner degismez; doldugunda tanimlanan kural uygulanir; her knob kendi araliginda kalir | [Adaptif ajan testleri](../tests/test_adaptive_agents.py) sekiz tunerli ajanda pencere, tekrarlanan guncelleme ve sinirlari; iki online ajanda sentetik rakip degisimi ve geri donusu kontrol eder |
| R4 / yuksek | Kayit/yukleme veya tekrar settlement ogrenmeyi ya da skoru bozar; uygulama gelistiricisi | Ayni durum/RNG ile kesintili ve kesintisiz devam; durum ve skor eslesmesi | Test edilen her elde settlement bir kez; ayni kayittan devamda aksiyonlar, skor, RNG ve ajan/tuner durumu ayni | [Oturum testleri](../tests/test_api.py) her Hold'em ajani icin dokuz el sonrasi sekiz ellik kesintili/kesintisiz devami, bandit icin el ortasinda geri yuklemeyi ve settlement tekrarini ornekler |
| R5 / yuksek | Guclenme ya da fark iddiasi pozisyon, sans veya veri sizintisindan kaynaklanir; deney + test sorumlusu | Dengeli karmalarda eslesmis A/B; bagimsiz tohum ortalamalari ve %95 GA | En az 50 tohum x 1000 el; genel fark ortalamasi >= +0.05 fis/el, genel %95 GA alt siniri > 0; her karmada alt sinir >= -0.05 fis/el | [Eslesmis deney testleri](../tests/test_experiment.py) denge, tekrar uretim, esik ve kayitli durumla back-to-back oracle'ini kontrol eder; farkli ajan tipleri kesif icindir, gercek eski/yeni surum kabul olcumu henuz yapilmadi |
| R6 / orta | Rakip degisimi veya odul gurultusu adaptasyonu bozar; ajan gelistirici + deney sorumlusu | Kontrollu rakip gecisi, odul izi, cok tohumlu karsilastirma; R5 esikleri ve knob sinirlari | Degisim sonrasi test edilen kararlar yasal ve knoblar sinir icinde; guclenme iddiasi yalniz R5 saglanirsa yapilir | [Adaptif ajan testleri](../tests/test_adaptive_agents.py) ve [drift/odul riski testleri](../tests/test_ai_robustness.py) sentetik gecisleri, yasal aksiyonlari ve tekil buyuk odul etkisini ornekler. [Uc rakip karmali pilot](AI_ROBUSTNESS_DRIFT.md) iki tohum/karmayla sinirlidir; guc kabul olcumu degildir |
| R7 / yuksek | Gerekce karar mekanizmasini yanlis yansitir; ajan gelistirici + test sorumlusu | Kaynak inceleme ve karar/gerekce back-to-back; gercek secim kurali oracle | Incelenen her gerekce secilen aksiyonu ve gercek secim olcutunu dogru belirtir; orneklerde 0 celiski | [Aciklama testleri](../tests/test_explain.py) temel bicimi ornekler. [Koc](../src/poker/explain/coach.py) MCTS icin ortalama getiri diyor; [MCTS](../src/poker/agents/mcts.py) en cok ziyaret edilen eylemi seciyor: celiski incelenmeli |
| R8 / orta | Ajan karari kullanici icin cok yavas; deney + uygulama gelistiricisi | Tek karar wall-clock suresi, ajan ve butce bazinda p95; sabitlenmis donanim/kosullar | Hedef: 400 iterasyonlu MCTS kararinda p95 < 300 ms; raporda donanim ve ornek sayisi belirtilir. Diger ajan esikleri olculmeden once belirlenecek | Yol haritasinda eski bir MCTS suresi var; p95, donanim ve Hold'em kapsaminda kanit yeterli degil. Yeni test planli |
| R9 / orta | Test iliskisi gecersizdir veya rastgeleligi yanlis yorumlar; test sorumlusu | Metamorfik test; kurallardan turetilmis onkosul ve iliski | Gecerli global renk permutasyonu icin test edilen showdown sonucu korunur; iliskilerin onkosullari ve kapsam disi durumlari belgelenir | [Metamorfik testler](../tests/test_metamorphic.py) motoru ve dokuz adaptif ajani; [referans testleri](../tests/test_reference_oracles.py) Kuhn/Leduc analitik politikalari kapsar. Onkosullar, gecersiz ornekler ve istatistiksel sinirlar asagidadir |
| R10 / yuksek | Egitim/test veri sizintisi veya yanlis etiket egitilmis adayi yaniltir; test + ajan gelistiricisi | Veri sozu, kaynagi, grup bazli bolme ve bagimsiz etiket kontrolu; poker motoru/gorunur bilgi oracle'i | Bolumler arasinda ayni el/oturum kimligi 0; her ornekte sema, kart tekilligi ve gorunurluk kurallari saglanir | [Sentetik veri kumesi](SYNTHETIC_HOLDEM_DATA.md), [kalite raporu](../data/ai_testing/heuristic_v1_quality.json) ve [model egitimi testleri](../tests/test_supervised_policy.py) split sizintisini, yasal etiketleri ve test etiketlerinin model secimine etkisizligini kontrol eder |
| R11 / orta | Veri degisimi, overfitting veya model dagitimi regresyona yol acar; ajan + test + uygulama gelistiricisi | Bagimsiz test, veri/model karti, drift ve rollback; sakli test ve onceki surum referansi | Egitim/dogrulama/test gruplari ayrik; surumler izlenebilir; rollback testi onceki durumu geri getirir. Performans iddiasi icin R5 | [Model karti](SUPERVISED_POLICY_MODEL.md) ve [drift taramasi](AI_ROBUSTNESS_DRIFT.md) veri/metric kaydini ornekler. Paketleme, oturum geri alma ve rollback kabul testleri Faz 4a 9'da acik |
| R12 / orta | Kontrol ve hata geri bildirimi eksik; uygulama gelistiricisi | API ve arayuz sozlesme testi; kullanicinin yasal aksiyonlari ve hata yaniti | Test edilen her yasal insan aksiyonu kabul edilir; yasa disi aksiyon 409 doner ve kaydi degistirmez | [API testleri](../tests/test_api.py) yasadisi aksiyon/rollback ve akisi ornekler; tum durumlar ve arayuzde kontrol testleri planli |

R5'in guven araligi elde degil bagimsiz kosu/tohum duzeyinde hesaplanir.
Eslesmis dagitimlar ve rakip yerlesimi onceden belirlenir; gelistirme
tohumlari nihai testte kullanilmaz. Karmalar icin ayri araliklar raporlanir;
coklu karsilastirma ve orneklem belirsizligi aciklanir. Yetersiz veriyle
esigin saglandigi iddia edilmez. Onceki 50 tohumlu olcumde button sirasi
urun akisi ile farkli ve rakiplere gore oturma sirasi sabitti; bu sonuc
sadece sinirli tarihsel baseline'dir.

### Metamorfik iliskiler ve referans oracle'lari

Tablodaki iliskiler [test_metamorphic.py](../tests/test_metamorphic.py) icin
gecerlidir; bir ornegin gecmesi tum oyun agacini veya tum ajanlari kanitlamaz.

| Iliski | Onkosul ve beklenen sonuc | Gecersiz uygulama ornegi |
| --- | --- | --- |
| MR1 Leduc renk izomorfizmi | Leduc destesinde her rank icin iki kartin renkleri birlikte degisir; ayni ranklar ve gecmisle bilgi kumeleri ve test edilen minimax karari korunur | Yalniz bir karti degistirip ayni karti iki kez kullanmak; Leduc'un renk yapisini Hold'em'e aynen tasimak |
| MR2 katki | Ayni elin yasal ardilinde her oyuncunun katkisi azalmaz | Yeni el acip onceki elin katkisi ile karsilastirmak |
| MR3 yukselme siniri | Diger kurallar, dagitim ve iki oyunda da yasal gecmis ayni; yuksek sinirin yasal aksiyonlari dusuk sinirin ust kumesidir | Dusuk sinirda zaten yasal olmayan gecmisi karsilastirmak veya bahis miktarini da degistirmek |
| MR4 ornek equity | Testteki Kuhn ranklari ve Leduc cift/yuksek kart senaryolarinda, ayni Monte Carlo butcesi ve tohumu ile ilgili siralama beklenir | Her oyunda sadece kisisel rank arttiginda equity artar varsayimi: Leduc'ta board eslesmesi kaybedilirse yuksek rank kaybedebilir; karsi ornek testtedir. Sonlu ornekleme kesin oracle degildir |
| MR5 tekrar uretim | Ayni oyun, baslangic ajan durumlari, RNG tohumu ve akis ayni el ve aksiyonlari uretir | Tohum ayni olsa da ajan durumu veya RNG tuketimi farkli iki surumun ayni eli urettigini varsaymak |
| MR6 deste sirasi | Leduc'ta ayni benzersiz kart kumesi ve kurallarla sadece deste sirasi degisir; numaralandirilan dagitim kumeleri esittir | Kart eklemek/cikarmak veya ayni seed ile ayni orneklenmis kartlarin secilmesini beklemek |
| MR7 bilgi kumesi | Ayni izleyici, yasal gecmis ve gorunen kartlarla Leduc'un uyumlu dunyalari izleyicinin ayni bilgi kumesini verir | Baska oyuncunun ozel kartlarini izleyiciye gorunur saymak veya acilmis board'u degistirmek |
| MR8 global renk permutasyonu | Tum kartlara birebir ayni renk permutasyonu uygulanir; ayni gecmiste yasal aksiyonlar, kazananlar ve getiriler korunur. Ajan icin ogrenilmis durum ayni tutulur | Tek bir karti yeniden renklendirmek flush yapisini bozabilir; testte gosterilir. Bir oyuncunun ozel kartini veya aksiyon gecmisini degistirmek bu iliski degildir |
| MR9 en iyi el | Ayni kart listesine yeni kart eklenir ve iki listede de en az bes kart vardir; en iyi bes kart kategorisi azalmaz | Preflop iki kart ile bes kartlik kategori karsilastirmak veya kart cikarmak |

MR8'de dokuz Hold'em ajani adaptasyondan sonra dort sokakta, uc global renk
permutasyonu ve iki seed ile denenir; test butcesi arama icin 6 iterasyon,
equity icin 8 ornektir. Berabere showdown ayrica 24 permutasyonla sinanir.
Rastgele ornekleme kullanan equity ve
arama ajanlarinda ayni seed tek basina donusturulmus kartlari secmez: tam
karar esitligi icin test, deste sirasini da bijeksiyonla donusturerek cekilisleri
eslestirir. Ayrica gercek sabit deste sirasinda flop durumunda her ajan icin
iki bagimsiz 256 karar orneginin aksiyon frekanslari karsilastirilir; aile
basina alfa 0.001 icin en fazla 27 karsilastirmaya Hoeffding/Bonferroni siniri
yaklasik 0.29'dur. Bu genis sinir ve az sayida durum kucuk farklari kacirabilir;
orneklere farkli deterministik sozde-rastgele tohumlar verilir ve teorik sinir
bagimsizlik varsayar. Basari dagilimlarin ayni oldugunun kaniti degildir.

Kuhn icin elle tanimlanan bir denge politikasi tam oyun agacinda oyuncu 0
degeri -1/18 ve NashConv 0 verir. Kuhn ve Leduc'ta her iki oyuncunun check-down
politikasi simetrik dagitimlar nedeniyle 0, ilk oyuncu bahis ve ikinci oyuncu
fold politikasi ilk oyuncuya 1 ante verir. Her zaman check/fold politikasinda
iki oyuncu da saparak birer ante kazanabildiginden NashConv 2'dir; bu ornek
sifir olasilikli dallarin best-response hesaplamasinda gezilmemesini de sinar.
Kuhn dengesi Leduc veya Hold'em icin karar oracle'i degildir. Hold'em'de
[el sirasi](../tests/test_hand_eval.py), yasal aksiyonlar ve
[showdown/bolusum kurallari](../tests/test_holdem.py) referanstir; tek bir
mutlak optimal hamle varsayilmaz. Motoru oracle olarak kullanan testler motorla
ortak hata tasiyabilir; elle hesaplanan ornekler bu riski yalnizca sinirlar.

## 4. Kalite ozellikleri ve kapsam disi alanlar

- **Dogruluk ve uyarlanabilirlik:** R1, R3, R5, R6; performans hedefi bir
  mekanizmanin guncellenmis olmasindan ayri degerlendirilir.
- **Saglamlik ve seffaflik:** R2, R7, R8, R9; karar suresi ayrica olculur.
  Su anki aciklamalar deterministik metin/ajan mantigidir, GenAI degildir.
- **Kullanici kontrolu:** R12 ile insanin kendi aksiyonlari ve hata bildirimi
  sinanir. AI'yi acil durdurma veya ajan kararini gecersiz kilma ozelligi
  varsayilmaz.
- **Gizlilik ve guvenlik:** Yerel SQLite dosyasi gizli kart ve oturum icerir;
  [README](../README.md) guvenilir yerel kullanim ve dosya korumasini belirtir.
  Hesap/kimlik dogrulama veya paylasimli, internet uzerinden guvenli kullanim
  bu stratejinin kabul kapsaminda degildir.
- **Toplumsal adalet ve fiziksel emniyet:** Bu yerel oyun demografik ozelliklere
  dayali karar veya fiziksel kontrol amaclamaz; demografik adalet ve kritik
  emniyet testleri mevcut kapsam icin uygulanmaz. Koltuk dengesi deneysel
  yanliligi ele alir, demografik adalet testi degildir.
- **GenAI/red teaming:** [Koc](../src/poker/explain/coach.py) mevcut durumda
  kural ve ajan hesaplamalari kullanir; LLM SDK/servisi yoktur. Bu nedenle
  mevcut urun icin N/A'dir. Izole ve sentetik bir alistirma tasarimi:
  [GenAI kapsam karari ve test alistirmasi](GENAI_TEST_EXERCISE.md).

## 5. Yurutme ve cikis kriterleri

1. R1-R4 ve R7 icin mevcut testleri temel al; eksik senaryolari ayri test
   maddeleri olarak uygula. Kanit adini, surumu ve sonucu raporla.
2. Faz 4a madde 2'deki deney duzenegini kurup dogrula; R5 ve R8'i olcmeden
   yeni guc veya gecikme sonucu ilan etme.
3. Egitilmis adayda R10-R11 veri/test kontrollerini uygula; model
   paketleme/rollback kabulunu Faz 4a 9 tamamlanmadan varsayma.
4. Her test icin surum, tohum/veri, ajan butcesi, ortam, oracle, beklenen ve
   gercek sonuc, bilinen sinirlar ve sorumlu rolunu sakla. Basarisiz veya
   belirsiz sonuclari gecti olarak raporlama.

Strateji belgesinin olusturulmasi bu risklerin giderildigi anlamina gelmez;
her riskin uygulama ve kabul durumu ayri takip edilir.
