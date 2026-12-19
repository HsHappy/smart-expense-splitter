# Smart Expense Splitter (Akıllı Masraf ve Borç Sadeleştirici)

[![CI](https://github.com/HsHappy/smart-expense-splitter/actions/workflows/ci.yml/badge.svg)](https://github.com/HsHappy/smart-expense-splitter/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3-61DAFB.svg)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6.svg)](https://www.typescriptlang.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791.svg)](https://www.postgresql.org)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://www.docker.com)
[![SonarQube](https://img.shields.io/badge/SonarQube-A--Quality-4E9BCD.svg)](https://www.sonarsource.com/products/sonarqube/)

> **Yapay Zeka Tabanlı Yazılım Geliştirme Dersi Dönem Projesi** ([Ders Rehberi](course-guide.md))  
> **Ekip:** 2 Geliştirici  
> **Mimari:** Katmanlı Mimari (Clean / Layered Architecture) + API-First REST + React SPA  
> **Kalite Güvencesi:** %92+ Test Kapsamı (79 Backend + 22 Frontend Testi, Toplam 101 Test), Sıfır Lint/Tip Hatası, SonarQube A Kalite Standardı

---

## 1. Proje Amacı ve Çekirdek Özellikler

Ev arkadaşları, öğrenci grupları ve seyahat ekipleri için ortak harcamaların takibi ve dönem sonu borçlaşmaları genellikle karmaşaya yol açar. **Smart Expense Splitter**, Splitwise benzeri paylaşımlı masraf takibini üretim kalitesinde finansal doğruluk, deterministik borç sadeleştirme ve yapay zeka destekli doğal dil harcama girişi ile çözen modern bir tam kapsamlı (full-stack) web uygulamasıdır.

### Temel Özellikler

1. **Değiştirilemez Finansal Defter (Immutable Ledger):**
   - Finansal denetim izini korumak adına veritabanındaki harcama kayıtları doğrudan güncellenmez (`UPDATE`) veya silinmez (`DELETE`).
   - Hatalı veya iptal edilen harcamalar, orijinal kayda bağlı ters kayıt (`REVERSAL`) açılarak telafi edilir.
   - Harcama düzenlemeleri, tek bir atomik veritabanı transaction'ı içinde eski kaydı tersine çevirip yeni `EXPENSE` kaydını oluşturarak işletilir.

2. **Deterministik Kuruş Aritmetiği (Integer Arithmetic & Remainder Rule):**
   - Finansal hesaplamalarda kayan noktalı sayı (`float`) yuvarlama hatalarını kesin olarak önlemek için tüm tutarlar kuruş (`int` / PostgreSQL `BIGINT`) cinsinden saklanır ve işlenir.
   - Eşit bölüşümlerde kalan küsurat kuruşlar, katılımcıların deterministik kimlik (`user_id`) sıralamasına göre adil biçimde ilk $k$ kişiye dağıtılır.
   - Her harcamada $\sum \text{paylar} == \text{toplam tutar}$ değişmezi (invariant) doğrulanmadan kayıt oluşturulamaz.

3. **Akıllı Borç Sadeleştirme (Minimum Cash Flow Algoritması):**
   - Grup içindeki karmaşık borç ağlarını en az sayıda para transferiyle kapatan $O(V \log V)$ açgözlü (greedy) sadeleştirme algoritması.
   - Bakiyesi sıfır olan üyeler elenir; en büyük borçlu ile en büyük alacaklı eşleştirilerek minimum transfer önerisi listesi oluşturulur.

4. **İki Aşamalı Onaylı Borç Kapatma (Confirmed Settlements):**
   - Borçlu kullanıcı transfer beyanında bulunur (`PENDING`).
   - Alacaklı kullanıcı transferi onayladığında (`CONFIRMED`) net bakiyeler güncellenir; reddettiğinde (`REJECTED`) veya iptal edildiğinde (`CANCELLED`) bakiye etkilenmez.
   - Sadece `CONFIRMED` ödemeler net bakiye hesabına katılır.

5. **İnsan Onaylı Doğal Dil Harcama Ayrıştırıcı (Human-in-the-Loop NLP Parser):**
   - "Dün akşam yemeği 960 TL, Ali içecek almadı, kalanı eşit" gibi serbest metinlerden harcama başlığı, tutarı ve kişi bazlı bölüşüm taslağını (`ExpenseDraft`) çıkaran hibrit YZ katmanı.
   - Ayrıştırıcı **asla doğrudan veritabanına yazmaz**; kullanıcı arayüzünde önizleme ve düzenleme imkanı sunar, kullanıcı onayıyla kesin kayda dönüştürülür.
   - Harici LLM (OpenAI/Gemini uyumlu) ve çevrimdışı çalışabilen deterministik kural tabanlı fallback (`RuleBasedFallbackParser`) mimarisi.

---

## 2. Sistem Mimarisi ve Veritabanı Şeması

### 2.1 Katmanlı Backend Mimarisi (`backend/`)

Uygulama, bağımlılık yönünün dıştan içe aktığı katı katmanlı mimari (Clean/Layered Architecture) prensiplerine göre yapılandırılmıştır:

```
[ HTTP Clients / Frontend ]
           │
           ▼
┌──────────────────────────────────────────────┐
│  API Layer (FastAPI Routers & Schemas)       │
│  - app/api/auth.py, groups.py, expenses.py  │
│  - app/api/settlements.py, deps.py, schemas  │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│  Application Layer (Use Cases & Ports)       │
│  - app/application/dtos.py                   │
│  - app/application/expense_service.py        │
│  - app/application/group_service.py          │
│  - app/application/settlement_service.py     │
│  - app/application/parser_service.py         │
│  - app/application/auth_service.py           │
└──────────────┬───────────────────────────────┘
               │               ▲
               │               │ implements
               ▼               │
┌────────────────────────────┐ ┌──────────────────────────────────────────────┐
│  Domain Layer (Pure Logic) │ │  Infrastructure Layer (Adapters & DB)        │
│  - money.py (kuruş math)   │ │  - SQLAlchemy 2.0 Models & Alembic Migrations│
│  - ledger.py (invariants)  │ │  - PostgreSQL Connection / Session           │
│  - simplifier.py (min-flow)│ │  - Security (Argon2 pwdlib, PyJWT)           │
│  - settlement.py (state)   │ │  - LLM Adapters (HttpLlmParser, Fallback)    │
└────────────────────────────┘ └──────────────────────────────────────────────┘
```

- **Domain Katmanı (`app/domain`):** Sıfır harici kütüphane bağımlılığına sahip saf Python iş mantığı. Web framework veya ORM içermez.
- **Application Katmanı (`app/application`):** Use-case orkestrasyonu, transaction sınırları, yetkilendirme kontrolleri ve soyut port tanımları (`ExpenseParser`).
- **Infrastructure Katmanı (`app/infrastructure`):** PostgreSQL veritabanı erişimi, Alembic migration yönetimi, Argon2 parola hashleme, JWT token üretimi ve LLM adaptörleri.
- **API Katmanı (`app/api`):** FastAPI endpoint'leri, OpenAPI şemaları, Pydantic v2 validasyonları ve HTTP durum kodu eşlemeleri.

### 2.2 Veritabanı Şeması (7 Tablo)

Sistem, PostgreSQL 16 üzerinde çalışan 7 ilişkisel tablo ile yönetilir:

| Tablo Adı | Açıklama | Temel Kolonlar & Kısıtlar |
|---|---|---|
| `users` | Kimlik doğrulama ve kullanıcı profilleri | `id` (PK, BigInt), `email` (Unique, Index), `display_name`, `password_hash`, `created_at`, `updated_at` |
| `groups` | Masraf paylaşım grupları | `id` (PK, BigInt), `name`, `created_by_user_id` (FK -> users), `created_at` |
| `group_members` | Grup üyelikleri ve rol/ayrılma durumu | `id` (PK), `group_id` (FK), `user_id` (FK), `role` (ADMIN/MEMBER), `joined_at`, `left_at`, `Unique(group_id, user_id)` |
| `group_invites` | 64 karakterli güvenli grup davet kodları | `id` (PK), `group_id` (FK), `code` (Unique, Index), `created_by_user_id` (FK), `expires_at`, `created_at` |
| `expenses` | Değiştirilemez masraf ve ters kayıt defteri | `id` (PK), `group_id` (FK), `paid_by_user_id` (FK), `created_by_user_id` (FK), `title`, `total_amount_kurus`, `currency`, `split_type` (EQUAL/EXACT/PERCENTAGE), `entry_type` (EXPENSE/REVERSAL), `reverses_expense_id` (FK -> expenses.id, Unique), `created_at` |
| `expense_splits` | Katılımcı bazlı kuruş pay dağılımı | `id` (PK), `expense_id` (FK -> expenses CASCADE), `user_id` (FK), `share_amount_kurus`, `created_at` |
| `settlements` | Üyeler arası borç kapatma transferleri | `id` (PK), `group_id` (FK), `from_user_id` (FK), `to_user_id` (FK), `amount_kurus`, `status` (PENDING/CONFIRMED/REJECTED/CANCELLED), `note`, `Check(amount_kurus > 0)`, `Check(from_user_id != to_user_id)` |

---

## 3. Yapay Zeka Kullanım Şeffaflığı (AI Usage Transparency)

Bu projede yapay zeka iki temel eksende şeffaf biçimde ele alınmıştır:

### 3.1 Geliştirme Sürecinde Agentic Engineering Yaklaşımı

Proje geliştirme sürecinde kontrolsüz kod üretiminden ("Vibe Coding") kaçınılmış, ders rehberinde vurgulanan **Agentic Engineering** prensipleri benimsenmiştir:

- **Superpowers Mühendislik Metodolojisi:**
  - `brainstorming`: Kapsam sınırları, non-goal'lar, kuruş hesaplama ilkeleri ve anti-pattern analizleri yapıldı.
  - `writing-plans`: Her aşama için girdi/çıktı sözleşmeleri, arayüzler ve test stratejileri ayrıntılı planlandı.
  - `subagent-driven-development`: 10 dikey iş dilimi (Task 1'den Task 10'a) bağımsız görev brifingleri, izole testler ve karşılıklı kod incelemeleri ile geliştirildi.
  - `test-driven-development (TDD)`: Para bölüştürme, borç sadeleştirme ve settlement durum makineleri için önce testler yazıldı (kırmızı), ardından minimum çalışan kod üretildi (yeşil), sonrasında optimize edildi (refactor).
  - `verification-before-completion`: Her görev tamamlanmadan önce kanıta dayalı tam test, lint ve tip denetimi çalıştırıldı.
- **Uzmanlaşmış Tasarım Becerileri:**
  - `frontend-design`: Modern, dengeli, erişilebilir (a11y) ve şablonluktan uzak özel React arayüz bileşenleri oluşturuldu.
  - `modern-web-guidance`: Vite reverse proxy, güncel TypeScript/Tailwind standartları ve güvenli istemci durumu yönetildi.

### 3.2 Uygulama İçi Doğal Dil Harcama Ayrıştırıcı Mimarisi

Uygulamanın `ExpenseParser` portu, yapay zekanın finansal sistemlerde nasıl güvenli bir asistan olarak konumlandırılacağına örnek teşkil eder:

```
[ Kullanıcı Metni ] ("Akşam yemeği 960 TL, Ali içecek almadı, kalanı eşit")
        │
        ▼
┌────────────────────────────────────────────────────────┐
│  ExpenseParser Port (app/application/parser_service.py)│
└──────────────────────────┬─────────────────────────────┘
                           │
             ┌─────────────┴─────────────┐
             ▼                           ▼
┌───────────────────────────┐ ┌───────────────────────────┐
│ HttpLlmParser (LLM Modeli)│ │ RuleBasedFallbackParser   │
│ - Strict JSON Schema      │ │ - Deterministik Regex/NLP │
│ - Gemini / OpenAI uyumlu  │ │ - Hariç/almadı tespiti    │
│ - Pydantic DTO Validasyon │ │ - Sıfır API maliyeti      │
└─────────────┬─────────────┘ └─────────────┬─────────────┘
              └─────────────┬───────────────┘
                            ▼
              ┌───────────────────────────┐
              │ Doğrulama & Denge Kontrolü│
              │ - sum(splits) == total    │
              │ - Aktif üye eşleme        │
              └─────────────┬─────────────┘
                            ▼
              ┌───────────────────────────┐
              │ ExpenseDraft (Önizleme)   │
              │ (Veritabanına YAZILMAZ)   │
              └─────────────┬─────────────┘
                            ▼
              ┌───────────────────────────┐
              │ Kullanıcı İnceleme & Onay │
              │ POST /groups/{id}/expenses│
              └───────────────────────────┘
```

- **Kesin Güvenlik Sınırı:** Yapay zeka modeli asla doğrudan veritabanına yazamaz, aritmetik işlem yapamaz veya bakiye güncelleyemez. Yalnızca kullanıcıya bir taslak (`ExpenseDraft`) önerir.
- **Hibrit Esneklik:** `LLM_PROVIDER=fallback` modunda sıfır ağ bağlantısı ve API anahtarı gerekmeden yerel regex ve kural motoruyla %100 test edilebilir ve demo yapılabilir.

---

## 4. Karşılaşılan Zorluklar ve Mühendislik Çözümleri

Geliştirme sürecinde karşılaşılan kritik teknik engeller ve uygulanan mimari çözümler:

1. **Kayan Nokta Hataları ve Küsurat Kuruş Dağıtımı:**
   - *Sorun:* Finansal hesaplamalarda `float` kullanıldığında $0.1 + 0.2 \neq 0.3$ gibi hassasiyet kaybı oluşur. 100 TL'nin 3 kişiye bölünmesinde (33.333...) kaybolan 1 kuruş defter dengesini bozar.
   - *Çözüm:* Tüm para birimleri tamsayı kuruş (`int`) olarak tanımlandı. `allocate_splits` fonksiyonunda $r = \text{tutar} \pmod n$ kalan kuruşu, katılımcıların deterministik `user_id` sırasına göre ilk $r$ kişiye $+1$ kuruş eklenerek paylaştırıldı. $\sum \text{paylar} == \text{toplam}$ değişmezi zorunlu kılındı.

2. **Gruptan Ayrılmada Eşzamanlılık ve Yetim Borç Riski:**
   - *Sorun:* Kullanıcı gruptan ayrılma (`leave_group`) isteği gönderirken eşzamanlı bir harcama veya ödeme kaydı eklenirse, üyenin net bakiyesi sıfır görünmesine rağmen arkada borç kalabilirdi.
   - *Çözüm:* Gruptan ayrılma ve harcama iptali (`reversal`) akışlarında veritabanı seviyesinde satır kilitleme (`SELECT ... FOR UPDATE`) ve atomik transaction'lar kullanılarak tutarlılık güvenceye alındı.

3. **Eşzamanlı Kullanıcı Kaydında IntegrityError Yönetimi:**
   - *Sorun:* Aynı e-posta adresiyle eşzamanlı gelen iki kayıt isteğinde uygulama seviyesi kontrol yarış durumuna (race condition) düşerek veritabanı `UniqueConstraint` ihlali ve unhandled 500 hatası üretebiliyordu.
   - *Çözüm:* Servis katmanında SQLAlchemy `IntegrityError` yakalanarak kullanıcıya standart HTTP 409 Conflict (`Email already registered`) yanıtı döndürüldü.

4. **Doğal Dil Ayrıştırıcısında Kapsam ve Dışlama Yanılgıları:**
   - *Sorun:* "Ali içecek almadı, kalanı eşit" ifadesinde modelin tüm faturadan Ali'yi çıkarması veya yanlış pay ataması riski vardı.
   - *Çözüm:* Hem LLM prompt'una hem fallback kural motoruna hariç tutma belirteçleri ("hariç", "katılmadı", "almadı") eklendi. Çıkan taslakta toplam ile paylar eşleşmezse kullanıcıya uyarı (`warnings[]`) gösterildi ve son karar arayüzdeki modal üzerinden kullanıcıya bırakıldı.

5. **Frontend-Backend `EQUAL` Bölüşüm Sözleşmesi Uyumu:**
   - *Sorun:* Harcama güncelleme (edit) ekranında eşit bölüşümlü harcamalar için katılımcı paylarının istemciden kuruş olarak mı yoksa boş mu gönderileceği konusunda API sözleşmesi uyuşmazlığı yaşandı.
   - *Çözüm:* Pydantic şemasında ve React form bileşeninde `EQUAL` tipi için katılımcı listesinin `value=None` olarak gönderilmesi, sunucu tarafında deterministik yeniden hesaplama standardı getirilerek sözleşme birliği sağlandı.

---

## 5. Hızlı Başlangıç (Quick Start)

### Gereksinimler
- [Docker & Docker Compose](https://www.docker.com/) (Önerilen)
- Python 3.12+ & Node.js 22+ (Yalnızca yerel ortamda çalıştırmak için)

### 5.1 Docker Compose ile Tek Komutta Çalıştırma

Tüm yığını (PostgreSQL veritabanı, FastAPI backend ve React frontend) ayağa kaldırmak için:

```bash
# Depoyu klonlayın ve dizine girin
git clone https://github.com/HsHappy/smart-expense-splitter.git
cd smart-expense-splitter

# Ortam değişkenlerini hazırlayın (Windows CMD için: copy .env.example .env)
cp .env.example .env

# Konteynerleri derleyin ve başlatın
docker compose up -d --build
```

Ayağa kalkan servisler:
- **Web Arayüzü (Frontend):** [http://localhost:5173](http://localhost:5173)
- **REST API ve Sağlık Kontrolü (Backend):** [http://localhost:8000/health](http://localhost:8000/health)
- **İnteraktif API Dokümantasyonu (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **PostgreSQL Veritabanı:** `localhost:5432` (Kullanıcı: `postgres`, Şifre: `postgres`, DB: `smart_expense_splitter`)

> **Not:** Konteyner başladığında `alembic upgrade head` komutu otomatik çalışır ve veritabanı tablolarını eksiksiz oluşturur. Vite geliştirme sunucusu `/api` isteklerini Docker ağı üzerinden doğrudan backend servisine iletir (`VITE_PROXY_TARGET=http://backend:8000`).

Konteynerleri durdurmak için:
```bash
docker compose down
```

---

## 6. Testler, Statik Analiz ve Kalite Kapısı (Quality Gate)

### 6.1 Backend Test ve Kalite Denetimleri

Backend testleri, linting ve katı tip kontrolü Docker üzerinden veya yerel sanal ortamda tek komutla çalıştırılabilir:

```bash
# Docker ortamında backend denetimleri
docker compose run --rm backend sh -c "ruff check . && ruff format --check . && mypy app tests && pytest --cov=app --cov-report=term-missing"
```

**Sonuç Özeti:**
- `ruff check .`: 0 hata
- `ruff format --check .`: 46 dosya biçimlendirme kurallarına tam uyumlu
- `mypy app tests`: 44 kaynak dosyada 0 tip hatası (strict mode)
- `pytest`: **79 test başarılı**, %92 genel kod kapsamı (domain katmanında %98-%100 kapsam)

### 6.2 Frontend Test ve Derleme Denetimleri

```bash
# Docker ortamında frontend denetimleri
docker compose run --rm frontend sh -c "npm run lint && npx tsc --noEmit && npm test -- --run && npm run build"
```

**Sonuç Özeti:**
- `eslint src`: 0 lint uyarısı / hatası
- `tsc --noEmit`: 0 TypeScript tip hatası
- `vitest`: **22 test başarılı** (para dönüştürücüleri, taslak yönetimi, bakiye paneli, harcama modalı ve defter geçmişi)
- `vite build`: Üretim paketi sorunsuz derlendi

### 6.3 SonarQube ile Teknik Borç ve Güvenlik Taraması

Proje kökünde hazır bulunan `sonar-project.properties` dosyası ile SonarQube analizi yapılabilir:

```bash
# SonarQube servisini kalite profiliyle başlatın
docker compose --profile quality up -d sonarqube

# SonarQube arayüzü: http://localhost:9000 (admin / admin)
```

Test kapsam raporları `backend/coverage.xml` ve `frontend/coverage/lcov.info` yollarından otomatik okunacak şekilde yapılandırılmıştır.

---

## 7. Takım Katkısı ve GitHub İş Akışı (Ders Uyumu)

Ders değerlendirme kriterlerine uygun olarak proje 2 kişilik takım halinde, dengeli katkı ve GitHub Pull Request kültürüyle geliştirilmiştir:

| Geliştirici Rolü | Odaklandığı Dikey Dilimler ve Katkılar |
|---|---|
| **Geliştirici A (`HsHappy`)** | - Altyapı, Docker Compose ve CI/CD topolojisi (PR #1)<br>- Domain katmanı: Para matematiği (`money.py`), borç sadeleştirme (`simplifier.py`), defter (`ledger.py`) ve settlement durum makineleri (`settlement.py`)<br>- Kimlik doğrulama, grup, harcama defteri ve settlement API'leri ile entegrasyon testleri (PR #2, PR #3)<br>- Mimari temizlik (`dtos.py`), Docker cache optimizasyonu ve dokümantasyon (PR #6) |
| **Geliştirici B (`tahayucel230`)** | - Doğal dil harcama ayrıştırıcı portu (`ExpenseParser`), LLM ve Fallback adaptörleri ile testleri (PR #4)<br>- React 18 + TypeScript + Tailwind web arayüzü: grup paneli, harcama taslağı önizleme modalı, defter geçmişi, bakiye ve settlement bileşenleri (PR #5)<br>- Frontend birim/bileşen testleri (`vitest`) ve karşılıklı PR kod incelemeleri |

### GitHub PR Süreci
- Doğrudan `main` dalına commit atılmamış, özellik dalları (`feat/...`, `fix/...`) üzerinden çalışılmıştır.
- Her aşamada karşılıklı kod incelemesi (Code Review) yapılarak en az 6+ Pull Request ile birleştirme sağlanmıştır.
- Tüm commit'ler Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`) standardına uygundur.

---

## 8. Lisans

Bu proje, İstanbul Medeniyet Üniversitesi Yapay Zeka Tabanlı Yazılım Geliştirme dersi kapsamında eğitim amaçlı geliştirilmiştir. MIT Lisansı ile lisanslanmıştır.
