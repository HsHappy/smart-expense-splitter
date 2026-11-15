# Ortak Harcama ve Akıllı Borç Sadeleştirici — Tasarım Dokümanı

**Tarih:** 2026-11-15  
**Bağlam:** Yapay Zeka Tabanlı Geliştirme Dersi Dönem Projesi ([course-guide.md](../../../course-guide.md))  
**Ekip:** 2 Geliştirici

---

## 1. Amaç ve Gerekçe

Ev arkadaşları, öğrenci grupları ve birlikte seyahat eden ekipler ortak harcamalarda kimin kime ne kadar borçlu olduğunu takip etmekte zorlanır; fişlerin ve "şu harcamaya X katılmadı" notlarının WhatsApp veya tablolarda birikmesi dönem sonunda karmaşaya yol açar.

Bu proje, günlük hayattan bilinen **Splitwise** kullanım modelini küçük ölçekli ama üretim kalitesinde bir mühendislik ürünü olarak uygular:
* Kullanıcılar harcamaları ister klasik formla ister doğal Türkçe/İngilizce cümlelerle girebilir *(ör. "Akşam yemeği 960 TL, Ali içecek almadı, kalanı eşit")*.
* Sistem arka planda **değiştirilemez bir finansal defter (immutable ledger)** tutar ve dönem sonunda herkesin **en az sayıda transferle** ödeşebileceği deterministik bir sadeleştirilmiş ödeme planı üretir.
* Ders rehberindeki (*Agentic Engineering*, katmanlı mimari, veritabanı tutarlılığı, güvenlik, A kalite teknik borç, test edilebilirlik, düzenli GitHub commit/PR geçmişi ve sunumda koda tam hakimiyet*) tüm kriterleri doğrudan karşılayacak şekilde tasarlanmıştır.

---

## 2. Hedefler, Kapsam Dışı (Non-Goals) ve Kaçınılacaklar (Anti-Goals)

### Hedefler (v1)
1. **Grup ve Üyelik Yönetimi:** Kayıtlı kullanıcıların grup oluşturabilmesi, davet kodu ile gruba katılabilmesi ve sadece üyesi olduğu gruplara erişebilmesi.
2. **Çift Girişli Harcama Deneyimi:** Klasik yapılandırılmış form + doğal dilden harcama taslağı çıkaran YZ ayrıştırıcısı *(insan onaylı önizleme ile)*.
3. **Değiştirilemez Defter (Immutable Ledger):** Harcamaların üzerine yazılarak silinmemesi; hatalı kayıtların ters kayıt (`REVERSAL`) ile düzeltilmesi ve tam denetim izi tutulması.
4. **Akıllı Borç Sadeleştirme:** Grup içi net bakiyelerden minimum transfer planı üreten saf, deterministik domain algoritması.
5. **Onaylı Borç Kapatma (Settlement):** Borçlunun "ödedim" bildirimini alacaklının onaylamasıyla (`PENDING` → `CONFIRMED`) bakiyenin düşmesi.
6. **API-First Python Backend:** İleride mobil istemci eklendiğinde değiştirilmeden kullanılabilecek OpenAPI belgeli REST API.
7. **Kalite ve Ders Uyumu:** Docker Compose ile tek komutta ayağa kalkan ortam, PostgreSQL kalıcılığı, yüksek birim/entegrasyon test kapsamı, SonarQube A-kalite ölçümü ve 2 kişilik dengeli PR/commit geçmişi.

### Kapsam Dışı (Non-Goals — v1)
* Çoklu para birimi ve döviz kuru çevirimi *(veritabanında `currency` alanı `TRY` varsayılanıyla yer alır, kur çevirisi v1'de yapılmaz)*.
* Aylık tekrarlayan otomatik abonelikler / zamanlanmış görevler *(cron/scheduler)*.
* Fiş fotoğrafı yükleme ve görsel OCR *(multimodal işleme)*.
* Gerçek banka / ödeme geçidi entegrasyonu *(transfer dışarıda yapılır, uygulama beyan ve onayı yönetir)*.
* Native mobil uygulama *(v1 sadece Web UI; API buna hazır olacak)*.

### Kaçınılacaklar (Anti-Goals)
* **"LLM Wrapper" Olmak:** Yapay zeka hiçbir zaman aritmetik hesaplama, bakiye güncelleme veya doğrudan veritabanı yazımı yapmaz. Tüm finansal hesaplamalar ve doğrulamalar deterministik Python kodundadır.
* **Kayan Nokta (`float`) Para Hatası:** Para tutarlarında kesinlikle `float` kullanılmaz; tüm tutarlar kuruş cinsinden tam sayı (`int` / PostgreSQL `BIGINT`) olarak işlenir.
* **Framework Sihri ve Kod Hakimiyeti Kaybı:** İş kuralları ORM veya web framework içine gömülmez; ekip üyeleri sunumda her katmanı satır satır açıklayabilir olmalıdır.

---

## 3. Kısıtlar

* **Ekip ve Süreç:** 2 geliştirici, birbirine yakın katkı ağırlığı. GitHub üzerinde sık, anlamlı commit geçmişi ve en az 3 Pull Request *(uygulamada her dikey özellik dilimi için ayrı branch + karşılıklı PR incelemesi uygulanacaktır)*.
* **Teknoloji Yığını:** Python 3.12+ (FastAPI), PostgreSQL, Web arayüzü (React + TypeScript + Vite), Docker & Docker Compose, SonarQube.
* **Geliştirme Ortamı Notu:** Mevcut Windows ortamında `git` ve `docker` hazır durumdadır; sistemdeki `python` komutu Windows Store kısayoluna düşmektedir (`py.exe` mevcuttur). Bu nedenle birincil geliştirme ve çalıştırma ortamı **Docker Compose** üzerinden standardize edilir; yerel komutlar için sanal ortam (`py -3 -m venv` veya konteyner içi çalıştırma) kullanılır.
* **YZ Şeffaflığı:** Hem geliştirme sürecinde kullanılan YZ araçları hem de uygulama içindeki doğal dil ayrıştırıcı modülü proje `README.md` dokümanında açıkça belgelenecektir.

---

## 4. Değerlendirilen Yaklaşımlar ve Seçilen Yol

| Yaklaşım | Özet | Artıları | Takasları | Durum |
| --- | --- | --- | --- | --- |
| **1. FastAPI (Katmanlı Mimari) + React/TypeScript (Vite)** | Saf REST API sunan katmanlı Python backend + ayrı SPA web istemcisi | Gelecekteki mobil hedefiyle %100 uyumlu; 2 kişilik paralel PR bölüşümü net; domain mantığı tamamen izole ve savunması kolay | İki ayrı proje/dil (`Python` + `TS`) için test ve SonarQube yapılandırması gerekir | **Seçildi** |
| **2. FastAPI + Jinja2 & HTMX** | Tek Python kod tabanında sunucu taraflı HTML parçacıkları | Tek dil, hızlı ilk kurulum | Kişi bazlı dinamik bölüşüm ekranında state yönetimi zorlaşır; ileride mobil için JSON API tekrarı doğurur | Elendi |
| **3. Django + DRF + React** | Django ORM ve hazır admin/auth ile REST API | Hazır admin paneli ve auth hızı | Django'nun örtük davranışları kod hakimiyeti savunmasını ve domain izolasyonunu zorlaştırır | Elendi |

---

## 5. Ürün Akışları ve Çekirdek İş Kuralları

### 5.1 Kimlik Doğrulama ve Grup Davetleri *(Geliştirici Kararları İşaretli)*
* **Kararım (Auth):** Kullanıcılar e-posta, görünen ad ve parola ile kayıt olur; `POST /auth/login` üzerinden kısa ömürlü JWT Bearer access token alır *(API-first ve gelecekteki mobil uyumu için cookie yerine Bearer JWT seçildi; SMTP sunucusu kurma yükünü önlemek için e-posta doğrulama/şifre sıfırlama e-postası v1'de kapsam dışıdır)*.
* **Kararım (Grup Daveti):** Grup sahibi/üyeleri paylaşılabilir bir davet kodu üretebilir (`POST /groups/{id}/invites`); diğer kayıtlı kullanıcılar bu kodla gruba katılır (`POST /groups/join`).
* **Yetkilendirme Kuralı:** Bir grubun harcamalarını, bakiyelerini ve ödeme önerilerini **yalnızca o grubun aktif üyeleri** görebilir ve değiştirebilir (IDOR koruması).
* **Gruptan Ayrılma Kuralı:** Net bakiyesi `0` olmayan bir üye gruptan ayrılamaz *(borçların yetim kalmasını önler)*.

### 5.2 Para Temsili, Tek Ödeyen ve Bölüşüm Matematiği
* **Tek Ödeyen Kuralı (v1):** Her harcama kaydında tek bir ödeyen üye (`paid_by_user_id`) bulunur; bir kullanıcı kendisi adına olduğu gibi gruptaki başka bir aktif üye adına da harcama girebilir *(çoklu ödeyen v1'de kapsam dışıdır)*.
* Tüm tutarlar **kuruş** cinsinden pozitif/işaretli `BIGINT` tam sayıdır *(ör. `960.00 TL = 96000`)*.
* Desteklenen bölüşüm modları:
  1. **Eşit Bölüşüm (`EQUAL`):** Seçilen katılımcılar arasında eşit paylaşım.
  2. **Kesin Tutar (`EXACT`):** Her katılımcının payı kuruş olarak açıkça verilir.
  3. **Yüzde / Oran (`PERCENTAGE`):** Katılımcı bazlı yüzdeler toplamı `%100` (`10000` baz puan) olmak zorundadır.
* **Kalan Kuruş Dağıtımı (Remainder Rule):** Bölünemeyen kuruşlar *(ör. `100` kuruş / 3 kişi = `33, 33, 33` + `1` kalan)* katılımcıların deterministik `user_id` sırasına göre ilk `k` kişiye `+1` kuruş eklenerek dağıtılır.
* **Değişmez (Invariant):** Her harcama kaydında `sum(splits.share_amount_kurus) == expense.total_amount_kurus` sağlanmadan kayıt oluşturulamaz.

### 5.3 Değiştirilemez Defter (Immutable Ledger) ve İptal/Düzenleme Yetkisi
* Oluşturulan bir harcama kaydı veritabanında güncellenmez (`UPDATE`) ve silinmez (`DELETE`).
* **Grup İçi Yetkilendirme Kuralı:** Bir harcamayı yalnızca o harcamayı oluşturan kişi (`created_by_user_id`), ödeyen kişi (`paid_by_user_id`) veya grup kurucusu iptal edebilir (`REVERSAL`) ya da düzenleyebilir; diğer grup üyelerinin iptal/düzenleme istekleri `403 Forbidden` ile reddedilir.
* Bir harcama hatalı girildiyse veya iptal edilecekse:
  * **İptal (`REVERSAL`):** Orijinal harcamaya `reverses_expense_id` ile bağlanan, tutar ve payları ters işaretli yeni bir defter kaydı oluşturulur. Aynı harcama ikinci kez iptal edilemez.
  * **Düzenleme:** Atomik tek bir veritabanı transaction'ı içinde eski harcama için `REVERSAL` kaydı + yeni tutar/paylarla yeni `EXPENSE` kaydı yazılır.
* Tüm kayıtlar `created_by_user_id` ve `created_at` taşır; grup akışında şeffaf tarihçe olarak görünür.

### 5.4 Akıllı Borç Sadeleştirme (Minimum Cash Flow)
* **Girdi:** Grubun tüm kesinleşmiş `EXPENSE` / `REVERSAL` kayıtları + yalnızca `CONFIRMED` durumundaki ödemeleri (`settlements`).
* **Net Bakiye:** Her üye için `net_balance = total_paid - total_owed + settlements_paid - settlements_received`. Tüm grup için `sum(net_balances) == 0` değişmezi doğrulanır.
* **Algoritma:**
  1. Bakiyesi `0` olan üyeler elenir.
  2. Alacaklılar (`net > 0`) ve borçlular (`net < 0`) tutara göre azalan *(eşitlikte `user_id` artan)* şekilde sıralanır.
  3. Her adımda en büyük borçlu ile en büyük alacaklı eşleştirilip `min(borç, alacak)` kadar transfer önerisi üretilir ve kalan bakiyeler sıfırlanana kadar devam edilir.
* **Çıktı:** `(from_user, to_user, amount_kurus)` listesi. Aynı zamanda `PENDING` durumundaki ödemeler kullanıcıya ayrı uyarı olarak gösterilir ki aynı borç iki kez ödenmesin.

### 5.5 Onaylı Ödeme Kapatma (Settlement)
* **Esnek Transfer Kuralı:** Grubun aktif herhangi bir üyesi (`from_user == current_user`), grubun başka bir aktif üyesine (`to_user != from_user`) `amount_kurus > 0` olacak şekilde `PENDING` ödeme kaydı açabilir. Ödemeler mevcut net borç tutarıyla sınırlandırılmaz ve grup seviyesinde bakiye kilidi (`SELECT ... FOR UPDATE`) gerektirmez; bekleyen ödemeler aynı iki kişi için çift ödeme uyarısı olarak arayüzde gösterilir.
* Alacaklı (`to_user`) bunu onayladığında (`CONFIRMED`) veya reddettiğinde (`REJECTED`), ya da alacaklı onaylamadan önce gönderen geri çektiğinde (`CANCELLED`) durum güncellenir.
* Geçersiz durum geçişleri (`CONFIRMED -> REJECTED` gibi) domain katmanında reddedilir; yalnızca `CONFIRMED` ödemeler net bakiye hesabına katılır.

### 5.6 Doğal Dil Harcama Ayrıştırıcı (YZ Katmanı)
* **İnsan Onaylı Akış:** Kullanıcı doğal dil kutusuna cümle yazar ve `POST /groups/{id}/expenses/parse` endpoint'ine gönderir. Bu endpoint **veritabanına harcama yazmaz**; yalnızca bir taslak (`ExpenseDraft`) döner. Kullanıcı web arayüzünde taslağı görür, gerekirse düzenler ve onayladığında normal `POST /groups/{id}/expenses` çağrısı ile kaydeder.
* **Adapter Mimarisi (`ExpenseParser` Portu):**
  * **LLM Adaptörü:** Yapılandırılabilir bir LLM sağlayıcısına *(env üzerinden seçilen API — örn. Gemini/OpenAI uyumlu veya yerel Ollama)* grup üye adlarını ve kullanıcı metnini gönderir; sıkı JSON şeması (Pydantic) ile ayrıştırır.
  * **Doğrulama ve Mutabakat:** Ayrıştırılan toplam tutar ile alt kalemlerin toplamı tutmuyorsa veya bilinmeyen üye adı döndüyse uyarı (`warnings[]`) üretir ya da tutarlı değilse kullanıcıya açık hata/düzeltme uyarısı verir.
  * **Fallback Adaptörü (`RuleBasedFallbackParser`):** API anahtarı tanımlı olmadığında, ağ kapalı olduğunda veya otomatik testlerde deterministik kural/regex tabanlı ayrıştırma yaparak sistemin her ortamda sorunsuz demo edilebilmesini sağlar.

---

## 6. Teknik Mimari ve Repo Yapısı

### 6.1 Katmanlı Backend Mimarisi (`backend/`)
Bağımlılık yönü dıştan içe doğrudur (`api -> application -> domain <- infrastructure`):
* `app/domain/`: Saf Python iş kuralları (FastAPI/SQLAlchemy importu **yasaktır**).
  * `money.py` (kuruş aritmetiği, kalan dağıtımı)
  * `ledger.py` (bakiye hesaplama, `sum == 0` değişmezi, iptal kuralları)
  * `simplifier.py` (minimum transfer algoritması)
  * `settlement.py` (durum makinesi kuralları)
* `app/application/`: Use-case servisleri, port arayüzleri (`ExpenseParser`, repository protokolleri) ve transaction sınırları.
* `app/infrastructure/`: PostgreSQL + SQLAlchemy 2.0 modelleri, Alembic migration'ları, JWT/Argon2 güvenlik yardımcıları, LLM & Fallback parser adaptörleri.
* `app/api/`: FastAPI router'ları, Pydantic v2 şemaları, bağımlılık enjeksiyonu ve hata eşlemeleri.

### 6.2 Web Arayüzü (`frontend/`)
* React + TypeScript + Vite SPA.
* Temel ekranlar: Giriş/Kayıt, Gruplarım & Davet Kodu ile Katılma, Grup Detay Paneli *(Özet Bakiyeler, Sadeleştirilmiş Ödeme Planı, Doğal Dil + Form Harcama Girişi, Harcama Taslağı Önizleme Modal/Kartı, Defter Geçmişi, Bekleyen/Onaylı Ödemeler)*.

### 6.3 Docker Compose Topolojisi
* `db`: PostgreSQL 16 (kalıcı volume + healthcheck)
* `backend`: FastAPI (uvicorn, Alembic migration)
* `frontend`: Vite dev / build + Nginx static sunum (API proxy)
* `sonarqube` *(opsiyonel Compose `profile: ["quality"]` altında)*: Yerel A-kalite teknik borç taraması.

---

## 7. Kalite, Güvenlik, Test ve 2 Kişilik GitHub Süreci

### Test Stratejisi
* **Domain Birim Testleri (`pytest`):** Para bölme, kalan kuruş dağıtımı, karmaşık borç döngülerinin sadeleştirilmesi, defter ters kayıtları ve settlement durum geçişleri için %95+ kapsam hedefi (veritabanı gerektirmez, milisaniyeler içinde çalışır).
* **Entegrasyon Testleri (`pytest` + gerçek PostgreSQL):** FastAPI test istemcisi ile uçtan uca auth, IDOR yetki kontrolleri, eşzamanlı/atomik harcama & iptal işlemleri ve fallback parser akışları.
* **Frontend Testleri:** Kritik hesap/form doğrulama ve taslak önizleme bileşen testleri (`vitest`).

### Güvenlik ve Kod Kalitesi
* Parola hashleme (`argon2` veya `bcrypt`), JWT imza doğrulaması, grup üyeliği kontrolü, sıkı CORS ayarları, `.env` sırlarının `.gitignore` içinde tutulması.
* Doğal dil girdilerinde prompt-injection'a karşı sistem/kullanıcı mesaj ayrımı + Pydantic şema doğrulaması + hiçbir LLM çıktısının doğrudan SQL/eval içine girmemesi.
* **Statik Analiz & SonarQube:** Backend'de `ruff` + `mypy`, frontend'de `eslint` + `tsc --noEmit`, proje kökünde `sonar-project.properties` ve GitHub Actions CI workflow'u.

### 2 Kişilik GitHub İş Akışı (Ders Kriteri Uyumu)
* `main` dalına doğrudan push yerine küçük, anlamlı özellik dalları (`feat/...`, `fix/...`) açılır; her ekip üyesi düzenli commit atar ve karşılıklı incelemeyle **en az 3 (hedef: 6+) Pull Request** birleştirilir.
* **Önerilen Dikey İş Bölümü (Yakın Ağırlık):**
  * İskelet & Altyapı (Docker, Postgres, CI, Auth) ortak/bölüşümlü başlar.
  * Geliştirici A ağırlıklı olarak: Domain Ledger + Borç Sadeleştirme Algoritması + Settlement Akışı + API/Entegrasyon Testleri.
  * Geliştirici B ağırlıklı olarak: Doğal Dil Parser (`LLM` + `Fallback`) + Grup/Harcama API'leri + React/TypeScript Arayüzü + E2E/UI Testleri.
  * SonarQube taraması, güvenlik sertleştirmesi ve `README.md` dokümantasyonu iki kişi arasında paylaştırılarak tamamlanır.

---

## 8. Uygulamacıya (Plan/Kodlama Aşamasına) Bırakılanlar

* Kesin veritabanı tablo/kolon adlandırmaları ve Alembic migration dosyaları.
* Kesin API URL sözleşmeleri ve Pydantic DTO alan adları *(OpenAPI ile belgelenmek şartıyla)*.
* Frontend görsel tasarım dili ve CSS/bileşen kütüphanesi tercihi.
* LLM adaptörünün varsayılan model/sağlayıcı seçimi *(env değişkenleriyle kolayca değiştirilebilir olması şartıyla)*.
