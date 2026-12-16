# Yol Haritasi (Roadmap)

Bu belge projenin teknik planini, test stratejisini ve olcum hedeflerini tutar.
Ozet tanitim icin [README.md](README.md).

---

## 1. Amac ve kapsam

Tek oyunculu, ogretici bir poker uygulamasi gelistirmek:

1. **Oyun**: Insan oyuncuya karsi AI rakipler; dogru poker kurallari.
2. **Ogrenme**: Her hamlenin "hangi yaklasima gore" yapildigini aciklayan koc katmani.
3. **Test**: ISTQB CTFL + ISTQB AI Testing tekniklerinin gercek kod uzerinde uygulanmasi.
4. **Olcum**: Ajanlarin basarisini istatistiksel olarak anlamli bicimde kiyaslamak.

Uygulama ve API yalnizca dort oyunculu limit Texas Hold'em sunar. Her masada
bir insan ve uc AI (ya da simulasyonda dort AI) bulunur. Kuhn ve Leduc motorlari,
ajanlari ve olcumleri ic arastirma ve testler icin korunur.

Oncelik: ISTQB AI Testing yaklasimlarinin uygulanmasi ve olculmesi projenin asil
amacidir. Oturum kaliciligi yuksek; erisilebilirlik ve yuk testleri dusuk onceliklidir.

## 2. Alinan kararlar (karar kaydi)

| # | Karar | Gerekce |
| --- | --- | --- |
| D1 | **Python-first** (motor + ajanlar + testler tek dilde), web icin FastAPI + sade JS | Ajan ve test gelistirme dongusu cok daha hizli; ayri TS/Node/Python servisleri ogrenme yukunu artiriyordu. Mevcut `.gitignore` da Python odakliydi. |
| D2 | **Kuhn + Leduc** ile basla, sonra Texas Hold'em | Oyun agaci kucuk, optimal strateji hesaplanabilir; MCTS/minimax/CFR kiyasi ve metamorfik testler icin ideal olcak. |
| D3 | **Durum = (kural, dagitim, gecmis)**, saf gecisler | MCTS/CFR/testler ayni nesneyi paylasabilir; onbelleklenebilir, tekrar uretilebilir. |
| D4 | Sonuclar **koltuk rolu (a/b)** ile anahtarlanir | Iki koltukta ayni ajan tipi oynayinca olcumler karismasin. |
| D5 | CFR **test oracle** olarak kullanilir | Kuhn'un bilinen oyun degeri (-1/18) ile mutlak dogrulama saglar. |
| D6 | Koltuklar eller arasi **degistirilir** | Ilk oynayan avantaji olcumu bozmasin. |
| D7 | Hold'em **dort oyunculu limit** (button'a gore SB/BB, bahis 2/2/4/4) | No-limit icin stack yonetimi, all-in ve yan pot gerekir; limit varyanti odagi strateji/test uzerinde tutar. |
| D8 | `PokerRules` **tek** motor: ante ya da blinds + sokak plani | Kuhn, Leduc ve Hold'em ayni durum makinesini kullanir; tek yerde test edilen tek davranis. |
| D9 | 52 kartli oyunda **ornekleme**, kucuk oyunda **numaralandirma** | `enumerable` bayragi; `sample_consistent_deal` her varyantta calisir. |
| D10 | Hold'em'de minimax/CFR **sunulmaz** | Yaniltici sonuc vermemek icin katalog oyun bazli filtrelenir. |
| D11 | Tum Hold'em akislarinda **4 koltuklu masa** | Her el 4 oyuncuyla oynanir; button, blindlar ve bahis sirasi koltuk rotasyonuyla dengelenir. All-in olmadigi icin yan pot yoktur. |
| D12 | Adaptasyon = **(1+1) tepe tirmanisi + anlamlilik kapisi** | Aciklanabilir, test edilebilir, kutuphane gerektirmez. Kapi, tek bir sansli/sanssiz pencerenin ajani yanlis yone itmesini onler. |
| D13 | MCTS'te **hesaplama butcesi** (iterations) knob'u degil | Butce dusurmek ajani zayiflatir, artirmak hep yardim eder; ikisi de "strateji ogrenme" degildir ve olcumu karistirir. |
| D14 | Urun akislarinda ajanlar **adaptif** | Sabit strateji secenegi kaldirildi; ayarlanamayan ic arastirma ajanlari raporda acikca belirtilir. |
| D15 | Uygulama ve API'de yalnizca **Texas Hold'em** | Kucuk oyunlar urun secenegi degil, arastirma ve test altyapisidir. |
| D16 | Hold'em masasi daima **4 koltukludur** | Egitim: bir insan + uc AI; simulasyon: dort AI ayni masada. Iki kisilik kiyaslama da diger iki koltuga AI ekler. |

## 3. Mimari

```
core.cards     saf fonksiyonlar (kart, deste, el kategorisi)
core.actions   Action (fold/check/call/bet/raise)
core.hand_eval 7 karttan en iyi 5'li el (kategori + tie-break tuple'i)
core.equity    Monte Carlo kazanma olasiligi (ayni zamanda ajanlar icin)
core.engine    LimitPokerState: degismez, gecmisten turetilen durum
               blinds/ante, button/pozisyon, coklu fold ve showdown muhasebesi
               apply() -> yeni durum, legal_actions(), returns(), information_set()
core.games     PokerRules + KUHN / LEDUC / HOLDEM
agents.*       BaseAgent.act(state, player, rng) -> Action
agents.equity  pot odds ajani (her varyantta calisir)
explain.coach  equity, pot odds, yaklasim karsilastirmasi
match.*        play_hand / play_match / profile_value / %95 GA
api.*          oturum yonetimi + REST + statik arayuz
```

Temel ilke: **ajanlar yasal olmayan aksiyon uretemez.** Motor reddeder, `play_hand`
ayrica dogrular (`IllegalAgentAction`). Bu, ajanlar icin bir "sozlesme testi"dir.

## 4. Fazlar

### Faz 0 - Temel (TAMAMLANDI)
- [x] Depo yapisi, `pyproject.toml`, venv, lint/tip temizligi
- [x] Kart modeli, deste, Leduc el kategorisi
- [x] Genel limit poker motoru (Kuhn + Leduc ayni motordan)
- [x] Yasal aksiyon dogrulamasi + savunma katmani
- [x] Onbellegi gecmis cozumleme (CFR/MCTS icin ~10x hiz)

### Faz 1 - Ajanlar (TAMAMLANDI)
- [x] Rastgele ajan (baseline)
- [x] Kural tabanli ajan (parametreli esik profili)
- [x] Equity / pot odds ajani (her varyantta calisir, ogretim icin ideal)
- [x] Minimax (alfa-beta) - mukemmel bilgi ust siniri
- [x] MCTS (determinizasyonlu UCT)
- [x] CFR (chance-sampled, CFR+ iyilestirmeleri)
- [x] `get_cfr_agent` onbellegi + is parcacigi kilidi

### Faz 2 - Ogretici katman (TAMAMLANDI - v1)
- [x] Monte Carlo equity (gozleme saygili, gizli kart sizdirmaz)
- [x] Pot odds hesabi ve tavsiye metni
- [x] 4 yaklasimin karsilastirmasi + anlasmazlik vurgusu
- [x] Rakip aksiyonlari icin Ingilizce gerekce akisi
- [ ] Kisisel ilerleme takibi (hata tekrar analizi, "en cok kaybettigin durum")
- [ ] Ders modu: senaryo kutuphanesi ("cift ile yuzlesme", "bluff yakalama")

### Faz 3 - Texas Hold'em (TAMAMLANDI - dort oyunculu limit)
- [x] 7 kartli el degerlendirici (kategori + tie-break, 21 kombinasyon)
- [x] Dort oyunculu **limit** Hold'em motoru (button'a gore blinds 1/2, bahis 2/2/4/4)
- [x] 4 sokak + kademeli board acilimi (0/3/4/5)
- [x] BB opsiyonu, sokak basina ilk konusan oyuncu, 3 yukseltme capi
- [x] 52 kartli destede ornekleme tabanli determinizasyon
- [ ] **No-limit** Hold'em (stack, all-in, pot-limit kurallari)
- [ ] Kart soyutlama / el gucu tablolari (buyuk oyunlar icin)
- [ ] Preflop tablo tabanli strateji + postflop arama
- [x] Dört koltuk, coklu bahis sirasi, button rotasyonu ve coklu fold

### Faz 3b - Simulasyon modu (TAMAMLANDI)
- [x] Dört AI'nin ayni Hold'em masasında oynamasi
- [x] Button rotasyonu ile pozisyon ve blind dengesi
- [x] **Adaptif** strateji: ajan kendi net sonucuna gore parametrelerini gunceller
- [x] Sabit strateji secenegi kaldirildi; egitim ve kiyaslama masalarinda da adaptasyon etkin
- [x] Adaptasyon izi (hangi elde, hangi parametre, neden) + son parametreler
- [x] Ayarlanamayan ajanlar raporda acikca belirtilir (minimax ve CFR yalniz ic arastirmada)
- [x] `/api/simulation` ucu + arayuzde *Simulasyon* sekmesi
- [x] Egitim masasinda insan + uc AI; simulasyonda dort AI

### Faz 3c - Ajan cesitliligi ve rakibe uyum (TAMAMLANDI)

Asagidaki sira, dusuk maliyetli ve mevcut altyapiyla olculebilir islerden baslar.
Yeni ajan/strateji eklemek tek basina yeterli degildir: ayni durumlarda kararlarin
gercekten farklilastigi ve baseline'lara karsi davranisin olculebildigi dogrulanmalidir.

1. [x] **Kural tabanli profil cesitliligi**: siki-pasif, gevsek-agresif gibi profilleri
   secilebilir rakipler olarak sun. `HeuristicProfile` altyapisini kullan.
   **Kabul:** profiller yasal aksiyon uretir ve ayni durumlardaki aksiyon dagilimlari
   davranissal testle farkli bulunur.
2. [x] **Epsilon-Nash karisimi ve somurulebilirlik olcumu**: CFR politikasina kontrollu
   uniform gurultu ekle; Kuhn/Leduc icin best-response tabanli NashConv olc.
   **Kabul:** epsilon=0 CFR politikasini korur; ic metrik sonucu raporlar.
   Epsilon karisim agirligidir, tek basina denge garantisi degildir.
3. [x] **Rakip modelleyen ajan**: rakibin fold/call/bet/raise egilimlerini gozleyip
   kararlarini bu modele gore ayarla. Mevcut tuner'dan ayri olarak rakip aksiyonlarini
   kullanir.
   **Kabul:** sentetik aksiyon gozlemleri fold/agresiflik profilini dogru yone kaydirir;
   gozlemler rakip bazinda tutulur ve online ogrenme test edilir.
4. [x] **IS-MCTS (Information Set MCTS)**: determinizasyonlu MCTS'teki strategy fusion
   riskini azaltmayi hedefle.
   **Kabul:** bilgi kumesi istatistikleri paylasilir; yasal ve tekrarlanabilir kararlar
   uretilir, Kuhn'da MCTS ve CFR ile eslesme kosusu yapilabilir.
5. [x] **Bandit tabanli strateji secici** (UCB): birden fazla profil/strateji
   arasindan gozlenen sonuclara gore secim yap.
   **Kabul:** gozlenen el getirileri UCB secimini etkiler, istatistikler rakip bazinda
   ayrilir ve simulasyon raporunda gorunur.

### Faz 3d - Ajan guclendirme ve yeni yaklasimlar (PLANLI)

Bu sirada her aday yasal aksiyon, gizli bilgi, adaptasyon ve kalicilik
regresyonlariyla dogrulanir. Farkli bir mekanizma veya daha yuksek karmasiklik
tek basina guclenme kaniti degildir; Faz 4 eslesmis kabul olcumu gereklidir.

1. [x] **MCTS rollout iyilestirmesi:** Rastgele rollout'a alternatif olarak
   kural veya equity destekli rollout adayi kur; mevcut MCTS ile ayni senaryo,
   arama butcesi ve farkli kararlar icin back-to-back, gelistirme tohumlarinda
   eslesmis A/B uygula. Karar suresini ve gercek hesaplama maliyetini raporla;
   aday urun varsayilani olmadan once bagimsiz Faz 4 kabul kosusunu uygula.
   Kural destekli rollout adayi yalniz deney bayragiyla acilir; mevcut urun
   varsayilani rastgele rollout olarak korunur. [Gelistirme olcumu](docs/MCTS_ROLLOUT_EXPLORATION.md)
   tamamlandi. [Bagimsiz kabul olcumu](docs/MCTS_ROLLOUT_ACCEPTANCE.md)
   12 iterasyon ve iki karma icin esikleri sagladi; urun varsayilani 400
   iterasyonda yeterince olculmediginden rastgele rollout olarak kalir.
   [Farkli iterasyon ve nominal sure butceli gelistirme taramasi](docs/MCTS_ROLLOUT_EXPLORATION.md#farkli-iterasyon-ve-nominal-sure-butceleri-gelistirme-taramasi)
   yeni butce icin ilerletme esiklerini saglamadi; 400 iterasyon yalniz iki
   tohumlu pilotta incelendi, sureli kosular deterministik kabul kaniti degildir.
2. [x] **Koltuk bazli rakip modeli:** Diger oyunculari ayri gozleyip stratejiyi
   uyarlayan aday; rakip kimligi, ayrik ogrenme, degisim ve kayit/yukleme
   testleri ile mevcut masa modeliyle karsilastir. [Kontrollu karsilastirma ve
   sinirlar](docs/SEAT_BASED_OPPONENT_MODEL.md); performans kabul deneyi Faz 4'te.
3. [x] **Baglamsal bandit:** Pozisyon ve sokak baglamiyla profil secen aday;
   kontrollu odul/baglam testleri ve mevcut banditle eslesmis karsilastirma.
   [Pilot ve sinirlar](docs/CONTEXTUAL_BANDIT_EXPLORATION.md); performans
   kabul kaniti degildir.
4. [x] **Veriyle egitilmis politika:** Faz 4a 6-7 uyarinca sentetik veri,
   sizintisiz bolumler ve izlenebilir bir ML adayiyla genelleme, veri ve
   model testlerini uygula. Kanit: [model karti](docs/SUPERVISED_POLICY_MODEL.md).

### Faz 4 - Test derinlestirme (DEVAM EDIYOR)
- [ ] **Hold'em ajan gucu olcumu ve iyilestirmesi (yuksek oncelik):** Once mevcut
  ajanlari 4 kisilik masalarda en az 50 bagimsiz tohum ve tohum basina 1000 elle,
  Faz 4a'daki duzeltilmis button, koltuk ve rakip sirasi dengesiyle, cesitli
  rakip karmalarina karsi olc. Sonraki strateji surumunu ayni deney kosullariyla
  karsilastir; gelistirme ve nihai degerlendirme tohumlarini ayir. Tohum bazli
  eslesmis el basi net fis farki, %95 guven araligi ve karar suresini raporla.
  Kabul: genel ortalama iyilesme en az +0.05 fis/el ve %95 GA alt siniri sifirin
  ustunde; her rakip karmasinda farkin %95 GA alt siniri -0.05 fis/el'den dusuk
  degil. Bu esikler deneyden once belirlenmis hedeflerdir; belirsizlik dahil bir
  kriter saglanmazsa guclenme iddia edilmez.
- [x] Birim + motor + API testleri
- [x] Metamorfik testler (MR1..MR7)
- [x] Kombinatoryal (pairwise) kapsama
- [x] Karar tablosu ve durum gecis kapsami
- [x] Istatistiksel anlamlilik (guven araligi)
- [x] CI (Python 3.12/3.13/3.14, kapsam esigi %85): test paketi import
  duzeltmesi sonrasi [uc GitHub Actions isi basarili](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49368314231).
- [x] Cok tohumlu ajan kiyaslamasi (bagimsiz kosular, tohum bazli %95 GA)
- [x] Mutation testing (`mutmut`) ile cekirdek test gucu olcumu; ilk tam kosu
  971 mutanttan 538 oldurulen, 307 hayatta kalan, 125 supheli ve 1 testsiz sonuc
  verdi. Tekerlek straight sinir durumu icin yakalanan eksiklik regresyon testiyle
  duzeltildi. `mutmut==3.10.0` ile sonraki tam taramada (kaynak snapshot'i
  `de59cd9`) 971 mutanttan 729'u olduruldu, 241'i hayatta kaldi ve 1'i testsiz
  kaldi; bu olcum son yuksek risk testlerinden once alinmistir ve yeni tam kosu
  yerine guncel hedefli regresyon kosusu kullanilmistir. Survivor dagilimi:
  engine 158 (55 `describe`, 54 `PokerRules.__post_init__`), hand_eval 47,
  cards 15, equity 10, actions 9, games 2. Testsiz mutant `hand_category`
  basit bir skor accessor'udur; dusuk riskli oldugundan test eklenmedi.
- [ ] Mutasyon iyilestirme havuzunu risk sirasiyla degerlendir: equity
  hesaplama/seed/ornek sinirlari, deste dagilim ve cekim sinirlari, gecersiz
  button, baslangic blind ve PokerRules yapilandirma sinirlarindan secilen 38
  eski mutant regresyon testleriyle [yeniden kosuldu ve olduruldu](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49624654186);
  ek yuksek risk ve bilgi-kumesi regresyonlariyla secim 69 davranissal mutanta
  genisletildi ve [tamami hedefli CI'da olduruldu](https://github.com/TsuyoitteNanDesuKa/poker-project/actions/runs/49872541275).
  Dort semantik olarak esdeger slice/encoding mutant'i disarida birakildi.
  Bu hedefli kosu tam 971 mutantlik survivor sayimini guncellemez; kalan
  havuzun guncel durumu ve esdegerligi henuz tamamen siniflandirilmadi.
- [x] Ozellik tabanli (property-based) testler (`hypothesis`)
- [ ] **ISTQB CT-PT uyumlu k6 performans testi (dusuk oncelik):** Resmi
  [ISTQB CT-PT syllabus v1.0 (2018)](https://istqb.org/?sdm_process_download=1&download_id=3591)
  kapsamindaki performans temelleri, olcum, yasam dongusu, test gorevleri ve
  arac secimini projedeki API'ye uygula. Bu madde ajanlarin poker stratejisi/
  fis basarisini degil, servis performans verimliligini olcer.
  - [ ] **Hedef, risk ve test plani (CT-PT bolum 1 ve 3-4):** Performans
    sorularini/kullanim risklerini ve paydas hedeflerini belirle; olculebilir
    yanit suresi, throughput, hata orani ve kaynak hedeflerini testten once
    kararlastir. Baslangicta varsayilan sayisal SLO uydurma; staging olcumu ve
    urun beklentileriyle gerekcelendir. API operasyon profili, eszamanlilik/
    istek gelis hizi, dusunme suresi, test verisi, on kosul/temizlik, ortam,
    sure, isinma, tekrar sayisi, sorumlular ve guvenlik/etik sinirlari planla.
  - [ ] **Is yukunu modelle (CT-PT bolum 1.3, 4.2):** Gercek kullanimi temsil
    eden k6 senaryolari kur: oturum acma, masa durumunu okuma, yasal oyuncu
    aksiyonu gonderme, yeni el/koc istekleri; benchmark/simulation gibi agir
    operasyonlari ayri profil olarak ele al. Kapali kullanici modeli ile
    acik arrival-rate modelinin varsayimlarini ayir; ramp-up/down, steady
    state ve ani yuk adimlarini acikca tanimla. Oturum/cookie, kullanici ve
    veri havuzlarini sanal kullanicilar arasinda cakismayacak sekilde yonet.
  - [ ] **Testleri tasarla ve uygula (CT-PT bolum 1-4; k6):** Her commit/CI
    icin yalniz kisa ve dusuk yuklu smoke; izole staging'de kontrollu load,
    stress, spike ve endurance senaryolari; risk ve mimari uygun gorurse
    scalability senaryosu. k6 checks ile HTTP/protokol ve is akisinin
    dogrulugunu, thresholds ile kararlastirilmis performans hedeflerini
    degerlendir. Test datasi/oturumlari icin setup-teardown ve kaynak
    sinirlarini uygula; uretim sistemine stress testi gonderme.
  - [ ] **Olc, analiz et ve raporla (CT-PT bolum 2 ve 4.4):** k6 response
    time p50/p90/p95/p99, throughput/iteration rate, checks ve hata oranlarini;
    servis/host telemetrisinden CPU, bellek, DB/SQLite, connection/worker,
    kuyruk ve ag gostergelerini birlikte kaydet. Ortalamayi tek basina
    kullanma; yuzdelik dilimleri, tekrar kosulari arasindaki dagilimi ve
    gerekirse varyansi raporla. Isinma ve steady-state araliklarini ayir, yuk
    profili ve ortamla iliskilendir, doygunluk/kuyruklanma/sizinti gibi failure
    belirtilerini ayirt et. Ham sonuc, script/config surumu, test ortami,
    limitler, sapmalar, bulgu ve takip onerilerini raporla.
  - [ ] **Arac ve yasam dongusu (CT-PT bolum 3 ve 5):** k6 secimini protokol
    kapsami, yuk modeli, metrik toplama, otomasyon, raporlama ve ekip
    becerileriyle gerekcelendir; k6 yuk ureticisinin kendisinin darboaz
    olmadigini dogrula. Erken asamada performans risklerini gozden gecir;
    CI'da smoke, staging'de yuk/limit ve release oncesi kararlastirilmis
    kabul kosularini ayir.
  - [ ] **Kabul:** Test plani, temsil edici ve tekrar edilebilir k6 senaryolari,
    test oncesi belirlenmis SLO/threshold'lar, k6 ve servis kaynak metrikleri,
    ham sonuc/ortam bilgisi, analiz ve paydas ozeti kayitli olsun. Threshold
    ihlali acikca basarisiz sayilsin; sistem mi yuk ureticisi mi limitte
    oldugu kanitla ayirt edilsin. Yuk testi raporlanmadan performans kabul
    iddiasi yapilmasin.
  - [ ] **Kaniti:** k6 scriptleri, calistirma talimatlari, test plani ve
    sonuc raporu `tests/performance/` veya `docs/performance/` altinda
    duzenlensin; test verisi/kimlik bilgisi commit edilmesin.

### Faz 4a - ISTQB AI Testing test stratejisi (YUKSEK ONCELIK - DEVAM EDIYOR)

**Kaynak:** [ISTQB CT-AI Syllabus v2.0](https://istqb.org/wp-content/uploads/2026/05/ISTQB-_CTAI_Syllabus_v2.0_Release.pdf),
17 Nisan 2026. Amac, yalnizca kazanma oranini iyilestirmek degil; AI test
tekniklerini poker uzerinde uygulanabilir, izlenebilir ve tekrarlanabilir
orneklerle sergilemektir. Asagidaki maddeler mevcut testleri yeniden yapmayi
degil, eksikleri belirleyip dogrulanabilir kanitla tamamlamayi hedefler.

Mevcut ajanlarin bazilari arama, kural veya online adaptasyon kullanir; hepsi
egitim veri kumesi kullanan ML modeli degildir. ML'ye ozel testler bir aday
egitilmis ajan/model icin uygulanir; diger ajanlara uygun olmayan metrikler
zorlanmaz. Gerektiginde mevcut ajana egitilmis bir politika veya bilesen
eklenebilir; uygulamada adaptif ajan davranisi ve 4 kisilik Hold'em korunur.
Kuhn/Leduc yalnizca ic arastirma ve test oracle'i olarak kalir.

1. [x] **Kapsam, riskler ve kalite kriterleri** (CT-AI bolum 1, 2 ve 4.3):
   Ajan turlerini, amaclarini, varsayimlarini, test seviyelerini ve risklerini
   belgeleyip dogruluk, uyarlanabilirlik, saglamlik, aciklanabilirlik, karar
   suresi ve kullanici kontrolu icin olculebilir kabul kriterleri belirle.
   Guvenlik ve toplumsal adalet gibi alanlarin poker icin uygulanabilirligini
   degerlendir; uygulanmayanlari gerekcelendir, pozisyon dengesiyle demografik
   ayrimciligi karistirma. **Kabul:** her riskin ilgili teknik, oracle, esik,
   test kaniti ve sorumlusu/uygulanmama gerekcesi kayitli. Strateji ve risk
   matrisi: [AI_TEST_STRATEGY.md](docs/AI_TEST_STRATEGY.md); risklerin
   giderilmesi ve planli kabul testleri sonraki maddelerde takip edilir.
2. [x] **Deney duzenegi ve istatistiksel oracle** (4.1.2-4.1.3, 6.1.3):
   Onceki olcumdeki sinirlari gider: button her elde ilerlesin, rakiplerin
   goreli oturma siralari ve koltuklar dengelensin; dagitim ve ajan rastgeleligi
   ayri yonetilsin. Eski/yeni surumler icin ayni onceden uretilmis dagitimlari
   ve eslesmis kosullari kullan; karar yollari ayrilabildiginden ayni tohumun
   tek basina ayni eli garanti ettigini varsayma. Gelistirme ve nihai test
   tohumlarini ayir; temsil edilen senaryolari, varyansi, %95 GA'yi, orneklem
   boyutunu ve gerekcesini, kaynak maliyetini raporla.
   **Kabul:** tekrar kosulan deney ayni dagitim ve sonuclari uretir; tum koltuk,
   button ve rakip sirasi sayimlari dogrulanir; Faz 4 hedefleri bu duzenekle
   test edilir. Onceki 50 tohumlu olcumu sinirlariyla tarihsel baseline say.
   Kanit: [eslesmis deney testleri](tests/test_experiment.py) ve
   [deney kullanimi](README.md#eslesmis-holdem-deney-duzenegi). Gercek ajan
   iyilesme olcumu Faz 4'te halen aciktir. 50 tohum x 1056 ellik
   [supervised-tree / heuristic karsilastirmasi](docs/AI_ROBUSTNESS_DRIFT.md#expanded-held-out-strength-comparison)
   orneklem tabanini karsilar; farkli ajan anahtarlari nedeniyle Faz 4 kabul
   olcumu degildir. Ayni anahtardaki postflop equity-call adayi 50 x 1056
   testte [kabul esiklerini karsilamadi](docs/AI_ROBUSTNESS_DRIFT.md#same-agent-heuristic-postflop-equity-call-filter);
   varsayilan davranis kapali kalir, yeni aday gelistirme split'inde secilip
   kullanilmamis test tohumlariyla yeniden degerlendirilmelidir. Ilk 10 test
   tohumu uzerindeki yalniz betimsel aksiyon dilimi analizi, [medium el
   kovasinda yogun mudahaleyi](docs/AI_ROBUSTNESS_DRIFT.md#post-hoc-action-slice-diagnostic)
   gosterir; aday seciminde bu test tohumlari kullanilmaz. `raise_pair=0.70`
   tek degiskenli gelistirme adayi da 50 tohumda baseline'dan dusuk sonuc
   verdi; [gelistirme taramasi](docs/AI_ROBUSTNESS_DRIFT.md#heuristic-pair-raise-development-screen)
   sonrasi held-out test yapilmadi. `medium call=0.55` adayi gelistirmede
   pozitif ama belirsiz ve karmalar arasinda degisken sonuc verdi; [gelistirme
   karsilastirmasi](docs/AI_ROBUSTNESS_DRIFT.md#heuristic-medium-call-development-screen)
   nedeniyle final teste alinmadi. Pot-odds'a duyarli medium-call hipotezi de
   50 gelistirme tohumunda olumsuz sonuc verdi; [gelistirme taramasi](docs/AI_ROBUSTNESS_DRIFT.md#heuristic-pot-odds-sensitive-medium-call-development-screen)
   sonrasinda ayrilmis test araligi calistirilmadi. Preflop gec-pozisyon
   medium-raise hipotezi pozitif ama belirsiz sonuc verdi; [gelistirme
   taramasi](docs/AI_ROBUSTNESS_DRIFT.md#heuristic-late-position-medium-raise-development-screen)
   nedeniyle test araligi calistirilmadi. Yalniz tahtadaki cift icin
   medium-raise adayi da [gelistirmede belirsiz](docs/AI_ROBUSTNESS_DRIFT.md#heuristic-board-only-pair-development-screen)
   kaldi ve final teste alinmadi. [Toplu hipotez ve sonuc ozeti](docs/AI_ROBUSTNESS_DRIFT.md#ajan-guclendirme-hipotezleri-toplu-sonuc)
   kanit turlerini ayri raporlar.
3. [x] **Adaptif ajan testleri** (4.1.1, 4.1.3): Ayni baslangic durumu ve
   kontrollu rakip davranisiyla ogrenme penceresi, parametre sinirlari, rakip
   degisimi, ogrenmenin devam etmesi ve kayit/yukleme sonrasi deterministik
   devam test edilsin. Guncelleme sonrasi yasal aksiyon ve gizli bilgi sinirlari
   icin regresyon calistir. **Kabul:** kontrollu girdiler beklenen durum
   degisimini saglar; ayni kayittan devam tutarlidir ve sinirlar ihlal edilmez.
   Kanit: [adaptif ajan testleri](tests/test_adaptive_agents.py) ve
   [oturum testleri](tests/test_api.py). Gizli bilgi kontrolleri dort sokak ve
   iki RNG tohumu ile sinirlidir; rakip kimligi degisimi sentetiktir, urundeki
   dort kisilik masa gozlemleri halen `table` altinda birlestirilir.
4. [x] **Metamorfik ve referans oracle'lari** (4.1.3, 6.1.5-6.1.6):
   Mevcut iliskilerin onkosullarini dogrula ve ajan kararlarini da kapsa:
   ornegin tum gorunen kartlarda gecerli global renk permutasyonu ve yasal
   aksiyon korunumunu test et. Rastgele ajanlarda uygun durumlarda tek karar
   esitligi yerine karar dagilimlarini karsilastir. Kuhn/Leduc referanslari ve
   Hold'em icin oyun kurallari ayri oracle'lardir; tek bir mutlak optimum
   varsayma. **Kabul:** her iliskinin onkosulu, beklenen donusumu, testi ve
   gecersiz ornekleri belgelenir. Kanit: [metamorfik testler](tests/test_metamorphic.py),
   [analitik referanslar](tests/test_reference_oracles.py) ve
   [iliski onkosullari ve sinirlari](docs/AI_TEST_STRATEGY.md#metamorfik-iliskiler-ve-referans-oraclelari).
5. [x] **A/B ve back-to-back** (6.1.9-6.1.10): Ayni senaryolarda eski/yeni
   ajanlarin karar ve getiri farklarini incele; A/B performans testi ile
   back-to-back davranis farki tespitini ayir. Referansin ortak hata
   tasiyabilecegini belirt; tekil karar farkini otomatik hata sayma.
   **Kabul:** Faz 4 esikleri ve karma bazli belirsizlik raporlanir;
   davranis farklarina incelenebilir ornekler eklenir.
   Altyapi: [deney kullanimi](README.md#back-to-back-karar-incelemesi).
   [Farkli ajan tipleriyle kesif karsilastirmasi](docs/AB_BACK_TO_BACK_EXPLORATION.md)
   ayni ajanin eski/yeni surumune iliskin kabul kaniti degildir. Ayni MCTS
   ajaninin iki rollout secenegi icin
   [bagimsiz kabul ve karar karsilastirmasi](docs/MCTS_ROLLOUT_ACCEPTANCE.md)
   tamamlandi; sonuc 12 iterasyonlu deney kosullariyla sinirlidir.
6. [x] **Veri kumesi ve ML adayi** (3.1-3.4, 5.1): Lisansi ve kaynagi
   belirli, tercihen sentetik poker verisi uret; bilgiler oyuncunun gorusuyle
   sinirli olsun, gizli kart sizintisi ve veri bolumleri arasi el/oturum
   sizintisi engellensin. Egitim, dogrulama ve bagimsiz test bolumlerini
   ayir; sokak, pozisyon, el gucu ve rakip tarzi temsilini incele. Semayi,
   araliklari, eksikleri, tekrarlari, aykiri degerleri, etiket kaynagini ve
   dogrulugunu test et; surum ve uretim tohumlarini kaydet.
   **Kabul:** yeniden uretilebilir veri karti ve otomatik veri kalite raporu;
   bolumler birbirinden bagimsiz ve sizintisiz. [Veri karti](docs/SYNTHETIC_HOLDEM_DATA.md),
   [ureticisi ve kalite kontrolleri](src/poker/ai_testing/dataset.py).
7. [x] **Egitim ve model testleri** (3.3-3.4, 6.1): Veriyle egitilen en az
   bir kucuk politika veya ajan bileseni olustur; egitim, ayar ve nihai testi
   ayri veriyle tekrarla, mevcut ajanlarla karsilastir. Siniflandirma
   kullaniliyorsa confusion matrix, accuracy, precision, recall ve F1'i uygun
   sinif/baseline ile raporla; strateji gucu icin net getiri ve yasal aksiyon
   testlerini ayrica kullan. Sinir agi kullaniliyorsa uygun noron kapsamlarini
   ve kisitlarini incele. Overfitting/underfitting icin egitim-dogrulama
   egrilerini ve sakli test sonucunu karsilastir.
   **Kabul:** veri/model surumu, metrikler ve tekrar uretim komutlari kayitli;
   yalnizca yuksek siniflandirma skoru poker gucu olarak sunulmaz. Kanit:
   [model karti ve held-out metrikler](docs/SUPERVISED_POLICY_MODEL.md),
   [egitim ve test kodu](src/poker/ai_testing/policy.py).
8. [x] **Robustluk, drift ve odul riskleri** (5.1, 6.1.4, 6.1.7): Gecerli
   ama zor oyun durumlari ve rakip stratejileriyle adversarial/kesif testleri
   yap; girdi dagilimi degisimi ile strateji/hedef iliskisindeki degisimi ayir.
   Rakip dagilimi degisiminde uyumu, performans dususunu ve odulun hedefi
   yaniltici bicimde optimize edilmesi riskini izle.
   **Kabul:** bilinen zor senaryolar, olcum esikleri ve yeniden uretilebilir
   hata ornekleri raporlanir; drift tespiti iyilesme garantisi sayilmaz. Kanit:
   [robustluk, drift ve odul riski raporu](docs/AI_ROBUSTNESS_DRIFT.md),
   [testler](tests/test_ai_robustness.py) ve
   [drift denetleyicisi](src/poker/ai_testing/drift.py).
9. [x] **Model belgeleme ve dagitim testleri** (6.1.2, 7.1): Her egitilmis
   model/ajan icin amac, kisitlar, veri kaynagi, surum, metrik, donanim,
   adaptasyon ve bilinen riskleri belgeleyen model karti olustur. Paketleme,
   API, kayit/yukleme, eski oturum uyumlulugu, smoke ve geri alma testleri
   planla; shadow/canary yalnizca ilgili dagitim akisi varsa uygula.
   **Kabul:** model surumu ve veri izi kayittan belirlenir; geri yukleme
   ve basarisiz degisim sonrasi onceki duruma donus test edilir. Kanit:
   [model karti, session surumu ve rollback sinirlari](docs/SUPERVISED_POLICY_MODEL.md),
   [paketlenmis model](src/poker/agents/models/heuristic_tree_v1.json),
   [model/API/session testleri](tests/test_supervised_policy.py).
10. [x] **GenAI kapsam degerlendirmesi ve uygulama** (4.2): Mevcut koc ve
    gerekce katmaninin GenAI/LLM kullanip kullanmadigini dogrula. Kullaniliyorsa
    guvenli test ortaminda kesifsel test, red teaming ve ciktinin poker
    kurallarina uygunlugunu degerlendir; kullanilmiyorsa bunu N/A gerekcesiyle
    kaydet ve mufredati gostermek icin poker disi, izole ve istege bagli bir
    LLM test alistirmasi tasarla. **Kabul:** kapsam karari ve varsa test
    senaryolari, oracle, sinirlar ve sonuclar belgelenir; dis servise veri
    gonderimi veya LLM entegrasyonu varsayilmaz. Kanit:
    [N/A karari ve izole alistirma tasarimi](docs/GENAI_TEST_EXERCISE.md).

**Bagimlilik sirasi:** 1 -> 2 -> 3-5; 6 -> 7 -> 8-9. Zor senaryolar (8)
mevcut ajanlarla da erken baslatilabilir. 10 bagimsizdir. Faz 4 performans
iddialari, 2'deki duzenek ve 5'teki karsilastirma tamamlanmadan kapatilmaz.

### Faz 4b - Sabit strateji rakibine karsi davranis testi (TAMAMLANDI)

Ajanlarin kontrollu ve degismeyen strateji profillerine nasil tepki verdigini
olc. Asagidaki rakipler test duzenegine ozeldir; urun ajan kataloguna
eklenmeleri gerekmez. Rakipler yalnizca kendi elini, acik board'u ve herkese
acik aksiyon/bahis bilgisini kullanir; rakiplerin gizli kartlarini girdi
almaz. Her rakip el gucune bakip bakmadigi ve sabit karar kuralina gore
tanimlanir; adaptasyon kapali, rastgele davranis varsa olasiligi ve RNG tohumu
sabitlenir.

| Sabit rakip profili | Davranis sozlesmesi | Olculen tepki / kapsadigi durum |
| --- | --- | --- |
| Surekli blöf / maniac | El gucunden bagimsiz, yasal oldugunda bet/raise; mumkun degilse call/check | Agresyon baskisi altinda fold/call/raise dagilimi ve rakibin asiri agresyonundan yararlanma |
| Calling station | Bet/raise etmez; yasal oldugunda call, yoksa check; fold yalnizca baska yasal devam aksiyonu yoksa | Ince deger bahislerinin ve bluff denemelerinin karsisindaki karar/getiri |
| Nit / fit-or-fold | Zayif/orta elde baski altinda fold, ucretsizse check; yalniz guclu elde devam ve deger icin agresyon | Baskiya asiri fold etme, sabirli deger oyunu ve guc esiklerinin kalibrasyonu |
| Tight-aggressive deger oyuncusu (TAG) | Dar guclu aralikla devam eder; guclu elde bet/raise, orta elde call/check, zayif elde fold; bluff yapmaz | Temkinli ama agresif deger oyununa karsi uyum ve aksiyon ayrimi |
| Loose-aggressive / secici bluff (LAG) | Daha genis aralikla oynar; guc kovalarinda sabit agresyon/call olasiliklari ve zayif elde belirli bluff frekansi kullanir | Sabit ama karisik agresyona karsi uyum; surekli bluffer'dan farkli olarak bluff frekansi ve el gucu iliskisi |
| Loose-passive / limper | Genis aralikla call/check; bet/raise yalnizca onceden tanimli nadir guclu-el kuraliyla | Pasif genis araliga karsi deger alma ve gereksiz agresyon riski |
| Yasal rastgele baseline | Her yasal aksiyondan esit veya onceden tanimli sabit olasilikla sec; elden ele ogrenmez | Stratejiye ozel tepkinin genel rastgele davranistan ayrilmasi |

Yedi profilin tumu deney duzeneginde uygulanir; urun ajan kataloguna
eklenmez. Ilk kesif pilotu surekli bluff, calling station, nit ve yasal
rastgele baseline ile baslatildi; genisletilmis testte yedi profil de kapsandi.
Mevcut sabit profiller (or. heuristic, tight-passive ve loose-aggressive)
degismeyen kontrol olarak yeniden kullanilabiliyorsa tekrar implement edilmez.
Urun ajaninin adaptasyon durumu ayrica degisken olarak test edilir; sabit
rakibin politikasi deney boyunca degismez.

- [x] Yedi sabit politika, yasal aksiyon ve gizli bilgi kullanmama testleri.
- [x] Ayni dagitim/rol RNG'leriyle eslesik baseline-treatment kosucusu;
  hedef aksiyonlarini sokak ve el-gucu kovasina gore raporlama.
- [x] Koltuk/button dengesi, tekrar uretilebilirlik, kaynak/plani uyumu ve
  adaptif hedef icin ilk guncelleme oncesi/sonrasi pencereler.
- [x] Ilk dort profille iki tohumlu kesif pilotu; kucuk orneklem ve
  normal-yaklasim araliklarinin sinirlari not edildi.
- [x] Ayri test split'inde yedi profil icin 12 tohum, iki karma, statik ve
  adaptif hedefle genisletilmis betimsel olcum.
- [x] Loose-passive'in guclu el disindaki agresyonuyla sozlesme arasindaki
  uyumsuzlugu gider; yedi profilin davranis sozlesmelerini odakli testlerle
  dogrula ve degisen politikayi yeni tohumlarla yeniden olc.
- [x] Tanimli iki sabit politika karmasini eslesik baseline ile kesifsel
  incele; uc rakibin birlikte degismesi nedeniyle bireysel etki iddia etme.
- [x] Onceki tekli `fixed_random` olcumunde eksik rakip el-gucu dilimini,
  orijinal izlerle eslesen tekrar kosularindan olustur ve kaydet.
- [x] Yedi profilin tumu icin rakip el-gucu dilimleri dahil kabul kanitini
  gozden gecir; karar ve kapsam sinirlarini raporla.

Uygulama, komutlar ve pilot bulgulari:
[sabit strateji deney kilavuzu](docs/FIXED_STRATEGY_EXPERIMENT.md).

- Ayni onceden uretilmis dagitimlari ve hedef ajanlari her sabit profil ile
  olc; profili olmayan eslesik baseline masasi da bulundur. Bir seferde bir
  rakip politikasini degistirerek etkiyi ayristir, ardindan tanimli karmalari
  kesifsel olarak dene.
- Button, hedef ajanin koltugu ve diger rakiplerin oturma siralarini dengele;
  adaptif ajanlarda ogrenme oncesi/sonrasi pencereleri ayri raporla.
- Hedef ajan ve rakip profili basina yasal fold/call/check/bet/raise
  dagilimlarini, el gucu/sokak dilimlerini, incelenebilir karar orneklerini ve
  tohum bazli net fis getirilerini raporla. Davranis farkini performans/getiri
  farkindan ayri tut.
- **Kabul:** her sabit politikanin yasal davranis sozlesmesi test edilir;
  senaryolar tekrarlanabilir ve koltuk/button dengelidir; sabit rakipli ve
  eslesik baseline sonuclari ile tohum bazli belirsizlik raporlanir. Farkli
  davranis tek basina iyilesme veya hata sayilmaz.

Kabul gozden gecirmesi tamamlandi; [yedi profil kaniti ve sinirlari](docs/FIXED_STRATEGY_EXPERIMENT.md#yedi-profil-kabul-kaniti-son-gozden-gecirme)
kaydedildi. Bu Faz 4b'nin davranis testi kabuludur; Faz 4 ajan gucu/iyilesme
kabul olcumu ayri ve acik kalir.

### Faz 5 - Ileri AI (ARASTIRMA)
- [ ] Kart soyutlama + CFR (Hold'em icin; yuksek hesaplama ve dogrulama maliyeti)
- [ ] Deep CFR (regret agi)
- [ ] NFSP (Neural Fictitious Self-Play)
- [ ] DQN / PPO tabanli ajan
- [ ] Insan loglarindan taklit ogrenmesi (behavioral cloning; veri kumesi gerekir)

### Faz 6 - Urunlesme
- [x] Oturum kaliciligi: SQLite ile el, skor ve ajan durumunu saklama; tarayicida devam etme
- [ ] Paylasilan skor tablolari
- [ ] Erisilebilirlik (klavye, ekran okuyucu, kontrast; dusuk oncelik)
- [ ] Docker imaji + tek komutla calistirma
- [ ] I18n (TR/EN)

---

## 5. Test stratejisi ve ISTQB AI Testing teknikleri

### 5.1 Uygulanan teknikler

| Teknik | Uygulama | Durum |
| --- | --- | --- |
| **Metamorfik test (MR)** | 7 iliski: renk izomorfizmi, katki monotonlugu, kural genisletmesi, equity monotonlugu, tekrarlanabilirlik, deste permutasyonu, determinizasyon tutarliligi | Uygulandi |
| **Kombinatoryal (pairwise) test** | Ajan esik parametreleri 3x3 kafes; her cift en az bir profilde | Uygulandi |
| **Karar tablosu** | (borc var mi x yukseltme hakki var mi) -> yasal aksiyon kumesi | Uygulandi |
| **Durum gecis testi** | Tum agac dolasimi; her tur ve her aksiyon tipi kapsandi | Uygulandi |
| **Sinir degeri / denklik sinifi** | Rank sinirlari, gecersiz girdiler, gecersiz kart sayilari | Uygulandi |
| **Sozlesme (API) testi** | FastAPI uclari, hata kodlari, oturum yasam dongusu | Uygulandi |
| **Istatistiksel oracle** | El basi getiri + %95 GA + anlamlilik karari | Uygulandi |
| **Kesin oracle** | CFR profili vs Kuhn oyun degeri (-1/18) | Uygulandi |
| **Referans oracle (el sirasi)** | Standard poker el kategorileri + tie-break | Uygulandi |
| **Degismezlik testi** | El degerlendirici kart sirasindan bagimsiz | Uygulandi |
| **Mutasyon testi** | `mutmut` ile `src/poker/core/` mutantlari; ilk kosu ve regressiyondan yakalanan eksigin testi | Uygulandi |
| **Ozellik tabanli test** | Uretilen yasal/yasak aksiyon dizileri ve kart permutasyonlari (`hypothesis`) | Uygulandi |
| **Back-to-back test** | Ayni durumu iki farkli yoldan uretip karsilastirma | Kismi (replay vs apply) |
| **A/B ve karsilastirmali test** | Ajan maclari, koltuk degistirmeli; eslesmis eski/yeni surum duzenegi Faz 4a'da | Kismi |
| **Veri kalitesi / onyargi kontrolu** | Dagitim sayimlari, olasilik tutarliligi | Uygulandi |
| **Performans / kaynak davranisi** | `elapsed_ms`, simulasyon maliyeti | Kismi |
| **Drift izleme** | Girdi ve rakip davranisi dagilimindaki degisimi ve performans etkisini izleme | Planli |

### 5.2 Metamorfik iliskiler (ayrintili)

| ID | Iliski | Ne dogrular? |
| --- | --- | --- |
| MR1 | Renk izomorfizmi: ayni ranklar, farkli renkler | Bilgi kumesi ve kararlar degismemeli |
| MR2 | Katki monotonlugu: oyun ilerledikce katkilar | Katkilar asla azalmamali |
| MR3 | Kural genisletmesi: `max_raises` artisi | Yasal aksiyon kumesi buyumeli (ust kume) |
| MR4 | Equity monotonlugu: kart gucu artisi | Kazanma sansi artmali |
| MR5 | Tekrarlanabilirlik: ayni tohum | Ayni el, ayni sonuc |
| MR6 | Deste permutasyonu | Dagitim kumesi ayni olmali |
| MR7 | Determinizasyon tutarliligi | `consistent_deals` dunyalari ayni bilgi kumesine dusmeli |
| MR8 | **Kuresel renk permutasyonu** | Tum kartlara ayni renk permutasyonu uygulanirsa kazanan degismemeli |
| MR9 | **Board monotonlugu** | Board buyudukce en iyi 5'li el kategorisi azalmamali |

### 5.3 Olcum hedefleri

| Metrik | Hedef | Simdiki |
| --- | --- | --- |
| Satir kapsami (poker) | >= %85 | %93 |
| Motor (core) kapsami | >= %95 | %94 |
| Test sayisi | >= 100 | 251 |
| CFR vs rastgele anlamlilik | %95 GA'da > 0 | Saglandi |
| Kuhn oyun degeri hatasi | < 0.01 | ~0.002 |
| MCTS yanit suresi (400 sim.) | < 300 ms | ~7 ms |
| Tek el oynatma (Hold'em) | < 10 ms | ~2 ms |
| Equity ajani el basi (Hold'em) | < 50 ms | ~33 ms |

---

## 6. Ajan ailesi (arastirma ve plan)

```
Temel / baseline
  Rastgele ajan ............................... [var]
  Kural tabanli (dengeli / siki-pasif / gevsek-agresif) [var]
  Equity / pot odds ............................ [var]

Arama tabanli
  Minimax + alfa-beta (mukemmel bilgi) ........ [var]  (Kuhn/Leduc; adil degil)
  MCTS / UCT (determinizasyonlu) .............. [var]  (tum varyantlar)
  IS-MCTS (information-set MCTS) .............. [var]  (tum varyantlar)
  CFR / CFR+ (denge stratejisi) ............... [var]  (Kuhn/Leduc)
  Epsilon-Nash (CFR + uniform karisim) ........ [var]  (Kuhn/Leduc)

Derin ogrenme
  Deep CFR (regret agi) ....................... [planli]
  NFSP (Neural Fictitious Self-Play) .......... [planli]
  DQN / PPO ................................... [planli]

Uyarlanabilir / davranissal
  Rakip modelleyen (aksiyon frekans profili) ... [var]
  Bandit tabanli profil secimi (UCB) ........... [var]
  Insan loglarindan taklit (behavioral cloning) [planli]

Meta
  Koc / aciklama ajani ........................ [var]
```

**Neden bu ailesi?** Projenin amaci "en guclu poker botu" degil; **farkli
yaklasimlarin ayni duruma nasil baktigini olcerek ogretmek**. Bu yuzden her
aileden en az bir temsilci var ve hepsi ayni arayuzu (`BaseAgent`) kullaniyor.

**Cesitliligi artirma arastirmasi:** literatur, acik kaynak altyapi ve onceliklendirilmis
Ajan onerileri icin [docs/AGENT_RESEARCH.md](docs/AGENT_RESEARCH.md). Her iddia
**[D]ogrulandi / [K]ismi / [B]ilgi tabanli** olarak isaretlidir.

---

## 7. Riskler ve azaltma

| Risk | Etki | Azaltma |
| --- | --- | --- |
| Eksik bilgi oyununda MCTS'in "strategy fusion" sorunu | Yaniltici oneriler | Determinizasyon + dokumantasyon + CFR referansi |
| CFR egitimi yavasligi (ic arastirma) | Yavas deneyler | Onbellek + is parcacigi kilidi; uygulama acilisinda egitim yok |
| Testlerin yavaslamasi (CFR) | CI suresi | Testlerde kucuk iterasyon; agir testler ayri isaretlenebilir |
| Kucuk oyunlardan Hold'em'e gecis | Yeniden yazim | Motor soyutlamasi + kademeli soyutlama (Faz 3) |
| Yerel SQLite dosyasinin kaybi | Oturum ve skor kaybi | Guvenli yedekleme; veritabani yolu ayarlanabilir |

---

## 8. Katkida bulunma kurallari

1. Yeni ajan: `BaseAgent` turet, `key/label_tr/description_tr` ver, `act` yasal aksiyon dondur.
2. Yeni kural: `PokerRules` ile tanimla; `tests/helpers.py` icin dagitim yardimcisi ekle.
3. Her yeni davranis icin test: en az bir birim testi + gerekliyse bir metamorfik iliski.
4. `pytest` yesil ve kapsam %85'in altina dusmemeli (CI bunu zorunlu kilar).
