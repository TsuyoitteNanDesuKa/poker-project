# Ajan Cesitliligi: Piyasa ve Literatur Arastirmasi

Tarih: 2026-11-30 · Kapsam: poker icin uretilmis stratejiler/ajanlar, mevcut acik kaynak
altyapi, bu projeye uygulanabilirlik.

## 0. Kaynak guvenilirligi (once bunu oku)

Bu arastirmada her iddia uc seviyeden biriyle isaretlidir:

| Isaret | Anlami |
| --- | --- |
| **[D]** | **Dogrulandi**: birincil kaynagin (arXiv/dokuman sayfasi) icerigi bu oturumda cekildi ve iddia orada goruldu. |
| **[K]** | **Kismi**: sayfa cekildi ama yalnizca basliklar/meta gorundu; iddia baslik + yazarlar + tarihle uyumlu, ayrinti gorulmedi. |
| **[B]** | **Bilgi tabanli**: kaynak bu oturumda dogrulanamadi (sayfa acilmadi / yonlendirildi). Alan bilgisine dayanir; **kullanmadan once kontrol edin.** |

Bu isaretler bilerek eklendi: bir arastirma dokumanindaki en tehlikeli sey, dogrulanmis
ve dogrulanmamis iddialarin ayni tonda yazilmasidir.

**Oturum icinde yapilan bir hata:** arXiv numaralarindan ikisini (1812.07263, 1411.5979)
hafizadan tahmin ettim; sorgulaninca alakasiz makalelere cikti. Bunlar kaynak olarak
**kullanilmadi**. Asagidaki tum numaralar sayfa basligiyla eslestirilerek dogrulandi.

---

## 1. Poker AI'nin ana cizgisi

| Donem | Yaklasim | Temsilci | Dogrulama |
| --- | --- | --- | --- |
| Kural/el gucu | Esik tabanli, el degerlendirme | Ticari botlar, "tight-aggressive" profiller | [B] |
| Denge (Nash) hesabi | CFR ailesi | Cepheus (HU limit hold'em) | [B] |
| Soyutlama + denge | Kart/bahis soyutlamasi + CFR/MCCFR | Claudico, Libratus | [D]* |
| Derinlik sinirli arama | Alt oyun cozumu + degerlendirme agi | DeepStack, ReBeL | [K] (yalniz baslik/meta) |
| Cok oyunculu | Plan (blueprint) + gercek zamanli arama | Pluribus | [B] |
| Birlesik ogrenme | Hem tam hem eksik bilgi | Student of Games | [K] (baslik dogrulandi, ozet degil) |

\* Libratus: Wikipedia sayfasi cekildi; CFR+ (Tammelin 2014) kullandigi, "action mapping"
yerine yeni bir endgame-solving yontemi getirdigi ve ~15 milyon cekirdek-saat hesap
gerektirdigi goruldu. Sonuc ayrintilari (rakipler, fark) bu oturumda dogrulanmadi.

---

## 2. Strateji aileleri ve dogrulanmis dayanaklar

### 2.1 Denge tabanli (regret minimization)

- **CFR / CFR+.** Eksik bilgili oyunlarda Nash dengesine yakinsayan algoritma ailesi.
  RLCard dokumani CFR'yi "eksik bilgili oyunlari cozmek icin regret minimizasyon yontemi"
  olarak tanimlar **[D]**. CFR+ (Tammelin, arXiv **1407.5042**) sayfasi cekildi **[K]**:
  baslik/yazar/tarih goruldu, ayrinti gorulmedi; Libratus'un CFR+ kullandigi Wikipedia'da
  goruldu **[D]**.
- **Discounted CFR.** Brown & Sandholm, "Solving Imperfect-Information Games via
  Discounted Regret Minimization", arXiv **1809.04040** **[K]** (baslik/yazar/tarih).
- **Monte Carlo CFR (MCCFR).** Ornekleme ile agac dolasimini ucuzlatir. Bu projedeki
  `CFRAgent` sans orneklemeli bir CFR+ uygulamasidir (bkz. `agents/cfr.py`).
- **Deep CFR.** Regret/strateji tablolari yerine sinir agi kullanir; soyutlama ihtiyacini
  azaltmayi hedefler. Brown, Lerer, Gross, Sandholm, arXiv **1811.00164** **[K]**
  (baslik/yazarlar/tarih goruldu; RLCard `DeepCFR` sinifini listeler **[D]**).

### 2.2 Arama tabanli

- **Minimax + alfa-beta.** OpenSpiel'de "thoroughly-tested" **[D]**. Eksik bilgide
  yalniz ust sinir olarak anlamli (projedeki gibi).
- **MCTS / UCT.** OpenSpiel'de mevcut **[D]**.
- **IS-MCTS (Information Set MCTS).** Cowley ve ark. 2012; OpenSpiel'de **"lightly tested"**
  isaretli **[D]**. Bu projedeki determinizasyonlu MCTS'in "strategy fusion" sorununu
  azaltmayi hedefler (bkz. ROADMAP riskler).
- **Max^n.** Cok oyunculu oyunlar icin; OpenSpiel'de **"lightly tested"** **[D]**.
  Ilgi: projede 3+ oyuncu eklenirse gerekli olabilir.

### 2.3 Derinlik sinirli cozum (alt oyun cozumu)

- **DeepStack** (Moravcik ve ark., arXiv **1701.01724**) **[K]**: baslik "Expert-Level
  Artificial Intelligence in No-Limit Poker"; ozet metni bu oturumda goruntulenemedi.
- **Depth-Limited Solving** (Brown, Sandholm, Amos, arXiv **1805.08195**) **[K]**.
- **ReBeL** (arXiv **2007.13544**) ve **Student of Games** (arXiv **2112.03178**,
  Bard ve ark.) **[K]**: baslik "A unified learning algorithm for both perfect and
  imperfect information games" **[D]** (Student of Games icin baslik dogrulandi).

### 2.4 Sinir agi / pekistirmeli ogrenme

- **NFSP** (Heinrich & Silver, arXiv **1603.01121**): "Deep Reinforcement Learning from
  Self-Play in Imperfect-Information Games" **[D]** baslik; RLCard'a gore NFSP, "bir ic RL
  ajani ve bu ajanin urettigi veriyle egitilen bir denetimli ajan" icerir, RL ajani olarak
  DQN kullanilir **[D]**.
- **DQN** (RLCard `DQNAgent`) **[D]**.
- **PPO / politika gradyani / AlphaZero-tarzi arama**: OpenSpiel'in JAX uygulamalari
  arasinda sayilir **[D]**.

### 2.5 Cok oyunculu ve populasyon

- **Pluribus** (6 oyunculu no-limit): Meta duyuru sayfasi bu oturumda acilmadi
  (yonlendirildi) → **[B]**. Alan bilgisi: plan stratejisi + gercek zamanli arama;
  cok oyunculuda Nash garantisi yoktur. **Kullanmadan once Science 2019 makalesinden
  dogrulayin.**
- **Lig / populasyon egitimi**: OpenSpiel dokumani "league and population training"
  destegini belirtir **[D]**.

### 2.6 Rakip modelleme ve somuru (exploitation)

Bu bolumde **dogrulanmis kaynak yok [B]**. Konu (Bayesian rakip modelleme, guvenli
somuru) literaturde vardir, ancak bu oturumda kullanilabilir bir birincil kaynak
cekilemedi. Asagidaki oneriler **proje icinde olculerek** dogrulanmalidir.

---

## 3. Acik kaynak altyapi (piyasa)

| Proje | Ne sunar | Dogrulama |
| --- | --- | --- |
| **OpenSpiel** (DeepMind) | Arama + regret + RL algoritma kutuphanesi; durum etiketleri (tested/lightly tested/known problems) | **[D]** |
| **RLCard** (Texas A&M DATA Lab) | DQN, NFSP, CFR, Deep CFR; kart oyunu ortamlari | **[D]** |
| **PokerKit** (uoftcprg) | Poker oyun motoru/simulasyon kutuphanesi; aktif bakim (son commit "dun") | **[K]** (depo sayfasi goruldu, ozellik listesi goruldu) |

Not: OpenSpiel'in cok hizli-gelisen bir yuzeyi var; algoritma durumlari ("lightly tested")
surumle degisir. Bir algoritmayi baz almadan once guncel durumuna bakin.

---

## 4. Bu projeye uygulanabilirlik: oneriler

Kriterler: (a) mevcut motorla uyum, (b) olculebilirlik (oracle), (c) ogreticilik,
(d) maliyet. Mevcut ajanlar: Rastgele, Kural tabanli, Equity, Minimax, MCTS, CFR.

| # | Ajan | Ailesi | Yeni mi? | Gerekce | Oracle | Maliyet |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **Parametreli kural profilleri** (siki-pasif, gevsek-agresif, vb.) | Kural | Hayir, mevcut sinifin varyasyonu | Sifir yeni algoritma; **ayni sinif, farkli profil** = hemen 4-6 farkli oyun stili | Profil basina beklenen davranis testi | Cok dusuk |
| 2 | **Rakip modelleyen ajan** (frekans sayaci, VPIP/agresiflik) | Uyarlanabilir | Evet | Mevcut `adaptive` altyapisi; sezgisel, ogretici ("rakip %70 bluff yapiyor") | Sentetik rakibe karsi sapmayi olcme | Orta |
| 3 | **Epsilon-Nash karisim** (CFR + gurultu) | Denge | Hayir, varyasyon | CFR'yi bilincli olarak somurulebilir hale getirip somuru olcmek | Somurulebilirlik (best response) | Dusuk |
| 4 | **IS-MCTS** | Arama | Evet | Strategy fusion'i azaltir; OpenSpiel'de var **[D]** (lightly tested) | CFR'ye karsi performans | Orta |
| 5 | **Kart-soyutlama + CFR (Hold'em)** | Denge | Evet | Hold'em'de CFR'yi mumkun kilar (simdi yok) | Kuhn/Leduc'te soyutlamasiz fark | Yuksek |
| 6 | **Bandit tabanli strateji secici** (UCB/Thompson) | Meta | Evet | Birkac ajan arasindan oyun icinde secim; adaptif modun dogal gelisimi | Bilinen rakipte dogru ajani secme orani | Orta |
| 7 | **Deep CFR / NFSP** | Derin | Evet | Literaturde onemli **[K]/[D]** | Kuhn degeri -1/18 | Yuksek, bagimlilik (PyTorch) |
| 8 | **Davranissal taklit** (insan loglarindan) | Ogrenme | Evet | Insan-benzeri stil | Taklit dogrulugu | Yuksek, veri yok |

### 4.1 Onerilen sira (azalan fayda/maliyet)

1. **Kural profilleri (1)** → hemen cesitlilik; testleri hazir (`HeuristicProfile` zaten
   dogrulaniyor).
2. **Epsilon-Nash karisim (3)** + **somurulebilirlik olcumu** → "dengeye ne kadar yakin"
   sorusuna sayisal cevap; mevcut `profile_value` altyapisini kullanir.
3. **Rakip modelleyen ajan (2)** → adaptif modun asil eksigini kapatir (simdiki adaptasyon
   yalniz kendi skorunu gozler).
4. **IS-MCTS (4)** → mevcut MCTS'in bilinen zayifligini hedefler.
5. **Bandit secici (6)** → simulasyon modundaki "kisa kosuda anlamsiz fark" bulgusunu
   (README) dogrudan hedefler.
6. Derin yontemler (7, 8) → yalniz ogrenme hedefi olarak, Faz 5.

### 4.2 Dikkat edilecekler (bu projeden ogrenilenler)

- **"Daha cok ajan" ≠ "daha cok cesitlilik".** Simulasyon modunda sabit/adaptif farki
  istatistiksel olarak anlamsiz cikti. Yeni ajan eklerken once **ayirt edilebilirlik**
  olculmeli: iki ajanin davranisi gercekten farkli mi? (Oneri: ajanlar arasi aksiyon
  dagilimi uzakligi, ornegin ayni durumlar uzerinde karar farki orani.)
- **Davranissal oracle sart.** MCTS hatasi (hep ilk aksiyon) yalniz "yasal aksiyon donuyor
  mu?" testiyle yakalanamadi. Her yeni ajan icin "rastgeleyi anlamli yenmeli" testi sart.
- **Hold'em'de CFR/minimax sunulmaz** (ROADMAP D10). Soyutlama olmadan bu iki aileyi
  Hold'em'e tasimak yaniltici sonuc verir.
- **Cok oyunculu (3+) ayri bir problemdir.** Nash garantisi kaybolur; Max^n gibi yontemler
  farkli varsayimlar ister. Uygulama 4-koltuklu masayi destekler, ancak CFR/minimax
  kucuk iki oyunculu arastirma oyunlariyla sinirlidir.

---

## 5. Uygulama durumu ve sonraki adimlar

Onerilen ilk bes is bu depoya eklendi: secilebilir heuristic profilleri, CFR + uniform
karisim, Kuhn/Leduc icin best-response tabanli NashConv, aksiyon frekansli rakip modeli,
IS-MCTS ve rakip basina UCB profil secicisi. Web uygulamasi ve API yalnizca
Hold'em'i ve bu oyunla uyumlu ajanlari sunar; Kuhn/Leduc ve CFR tabanli ajanlar
ic arastirma ve testlerde korunur.

`EpsilonNashAgent.epsilon` uniform karisimin agirligidir; epsilon degeri tek basina
denge yakinsama garantisi vermez. Bu nedenle NashConv olcumu Kuhn/Leduc icin
ic arastirma kodunda ayri hesaplanir; uygulamada bir API ucu olarak sunulmaz.

Sonraki arastirma adimlari:

1. Hold'em kart soyutlamasi + CFR; maliyet ve dogruluk oracle'lari once prototipte
   olculmeli.
2. Deep CFR / NFSP ve davranissal taklit; egitim bagimliliklari ve veri ihtiyaci ayri
   degerlendirilmeli.
3. [B] isaretli iddialari (Pluribus, Cepheus, rakip modelleme literaturu) birincil
   kaynaklardan dogrula ve bu belgeyi guncelle.

## 6. Kaynaklar

Bu oturumda sayfasi acilanlar:

- RLCard algoritma dokumani — https://rlcard.org/algorithms.html **[D]**
- OpenSpiel algoritma tablosu — https://openspiel.readthedocs.io/en/latest/algorithms.html **[D]**
- Student of Games — https://arxiv.org/abs/2112.03178 **[K]/[D baslik]**
- DeepStack — https://arxiv.org/abs/1701.01724 **[K]**
- Deep CFR — https://arxiv.org/abs/1811.00164 **[K]**
- NFSP — https://arxiv.org/abs/1603.01121 **[D baslik]**
- Depth-Limited Solving — https://arxiv.org/abs/1805.08195 **[K]**
- Discounted CFR — https://arxiv.org/abs/1809.04040 **[K]**
- Libratus (Wikipedia) — https://en.wikipedia.org/wiki/Libratus **[D]**
- PokerKit — https://github.com/uoftcprg/pokerkit **[K]**

Acilamayan / dogrulanamayanlar (**kullanmadan once kontrol**):

- Pluribus (Meta duyuru sayfasi yonlendirildi)
- Science 2015 (Cepheus), Science 2017 (Libratus), Science 2019 (Pluribus): sayfalar acilamadi
- ReBeL (arXiv 2007.13544), CFR+ (arXiv 1407.5042): sayfa cekildi, ozet metni dogrulanamadi
