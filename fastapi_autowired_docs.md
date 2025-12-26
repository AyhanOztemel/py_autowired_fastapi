# FastAPI ile py_autowired: Runtime Dependency Injection

Bu dokümantasyon, FastAPI uygulamalarında `py_autowired` kütüphanesi kullanılarak
runtime'da otomatik dependency injection (bağımlılık enjeksiyonu) yapılmasını açıklamaktadır.

## Genel Bakış

`py_autowired` sistemi, .NET Core veya Spring'deki IoC Container mantığını Python'a taşır.
Soyut arayüzler (interface) üzerinden kayıt yapılır ve container otomatik olarak
somut implementasyonları bularak instance'ları oluşturur.

## Yaşam Döngüleri (Lifetime)

Container üç farklı yaşam döngüsü destekler:

| Yaşam Döngüsü |               Açıklama                |      Kullanım Senaryosu         |
|---------------|---------------------------------------|---------------------------------|
| **Singleton** | Uygulama boyunca tek instance         | Konfigürasyon, cache servisleri |
| **Scoped**    | Her scope (request) için tek instance | Repository, UnitOfWork          |
| **Transient** | Her çağrıda yeni instance             | Hafif, stateless helper'lar     |

### Bağımlılık Enjeksiyonu ve Soyutlama Standartları
Bu doküman, projedeki soyut arayüz (interface) ve soyut (abstract) sınıf tanımlama standartlarını ve bu yapıların auto_inject mekanizması tarafından nasıl işlendiğini kapsar.

## 1. İsimlendirme Standartları
Soyut arayüz veya abstract sınıf tanımlanırken, sınıf isimlerinin aşağıdaki öneklerden (prefix) biriyle başlaması zorunludur:

I: Saf arayüz (Interface) tanımlamaları için (Örn: IDataBase).

ABS: Büyük harf standartlı soyut sınıflar için (Örn: ABSLogger).

Abs: PascalCase standartlı soyut sınıflar için (Örn: AbsProvider).

## 2. Otomatik Örnekleme (Auto-Injection) Mekanizması
auto_inject sistemi, yukarıdaki standartlara uygun olarak tanımlanan yapıları tarar ve şu adımları izler:

Sınıf Bulma ve Miras Alma
Sistem, belirtilen öneklerle (I, ABS, Abs) başlayan soyut sınıfları miras alan tüm somut (concrete) sınıfları tespit eder.

Nesne Oluşturma (Instantiation)
Tespit edilen somut sınıflardan çalışma zamanında (runtime) birer örnek (instance) oluşturulur.

Otomatik Atama Kuralları
Sistem, oluşturulan bu örnekleri ilgili sınıflara enjekte ederken belirli bir isimlendirme şablonu arar.
Bir değişkenin otomatik olarak doldurulması için şu kurala uygun olması gerekir:

Küçük Harf Başlangıcı: Sınıf isminin küçük harfle başlaması.

Sonek (Suffix): instance değişken  isminin _instance ile bitmesi.

Örnek_1: > Eğer somut sınıfın adı DatabaseService ise, bu sınıfın örneği otomatik olarak databaseService_instance isimli değişkene atanır.
Örnek_2: > Eğer somut sınıfın adı Database_Service ise, bu sınıfın örneği otomatik olarak database_service_instance isimli değişkene atanır.
Örnek_3:!!! > Eğer somut sınıfın adı Database_Service ise, bu sınıfın örneği  database_Service_instance şeklinde "S" büyük harf  olamaz hata verir.

## Kurulum ve Kayıt

### register.py

```python
from autowired.ioc_container import IContainer
from application.abstracts.service_interface import IService
from repository.repo import IRepo
from common.helper import IHelper
from application.domainlogic.logic import ILogic, IMogic

# Container instance'ı oluştur
container = Container( strict_interfaces= False)
Container._instance = container

# 👈 Eğer ioc_container bağımsız kullanlılacaksa
#resolve yerine static provider method kullanmak istedğimizde
#resolve her seferinde container instance oluşturmak zorunda

# Soyut arayüzleri kaydet - somut implementasyonlar otomatik bulunur
container.register_singleton(IService)   # → Service otomatik bulunur
container.register_scoped(IRepo)         # → RepoImpl otomatik bulunur
container.register_transient(IHelper)    # → Helper otomatik bulunur
container.register_scoped(ILogic)        # → Logic otomatik bulunur
container.register_scoped(IMogic)        # → Mogic otomatik bulunur
```

**Not:** `strict_interfaces=False` ayarı, somut sınıfların da doğrudan
kaydedilmesine izin verir. `True` yapıldığında yalnızca soyut arayüzler kaydedilebilir.

## FastAPI Entegrasyonu

### Lifespan ile Auto-Inject

FastAPI'de bağımlılıkların düzgün çalışması için `lifespan` kullanılmalıdır.
Aksi halde instance'lar `None` olarak kalır.

```python
from fastapi import FastAPI
from contextlib import asynccontextmanager
from autowired.py_autowired import auto_inject
from registe.register import container

@asynccontextmanager
async def lifespan(app: FastAPI):
    auto_inject(container)
    print("Lifespan: Bağımlılıklar bağlandı")
    yield

app = FastAPI(lifespan=lifespan)
```

### Controller Yapısı

```python
class Controller:
    def __init__(self):
        self.service_instance = None
        self.repo_instance = None
        self.helper_instance = None
        self.logic_instance = None
        self.mogic_instance = None

    def get_summary(self):
        return {
            "repo_id": id(self.repo_instance),
            "service_id": id(self.service_instance),
            "helper_id": id(self.helper_instance),
            "logic_id": id(self.logic_instance),
            "mogic_id": id(self.mogic_instance)
        }
```

## Scope Davranışları

### 1. Endpoint Scope (Varsayılan)

Her endpoint otomatik olarak bir scope oluşturur.
Aynı endpoint içindeki tüm scoped instance'lar aynı ID'ye sahiptir.

```python
@app.get("/test1111")
async def test_1111():
    c6 = Controller() 
    c10 = Controller()
    # c6.repo_instance ve c10.repo_instance aynı ID'ye sahip (scoped)
    # c6.helper_instance ve c10.helper_instance farklı ID'ye sahip (transient)
```

### 2. Explicit Scope (with bloğu)

`with container.create_scope()` kullanıldığında yeni bir scope oluşturulur.

```python
@app.get("/test2222")
async def test_2222():
    with container.create_scope():
        c1 = Controller()
        c2 = Controller()
        # Aynı with bloğu içinde scoped instance'lar aynı ID
```

### 3. Çoklu Scope Blokları

Her `with` bloğu ayrı bir scope oluşturur, bu nedenle scoped instance'lar
farklı ID'lere sahip olur.

```python
@app.get("/test3333")
async def test_3333():
    with container.create_scope():
        c3 = Controller()
        id3 = id(c3.repo_instance)
    
    with container.create_scope():
        c4 = Controller()
        id4 = id(c4.repo_instance)
    
    # id3 != id4 → Farklı scope'lar, farklı instance'lar
```

### 4. Nested Fonksiyonlar

İç içe fonksiyon yapıları tek scope olarak değerlendirilir.

```python
@app.get("/test4444")
async def test_4444():
    def scope():
        c7 = Controller()
        c8 = Controller()
        
        def scope2():
            c13 = Controller()
            c14 = Controller()
        
        scope2()
    
    scope()
    # Tüm instance'lar aynı scope içinde → scoped olanlar aynı ID
```

## Davranış Özeti

```
┌─────────────────────────────────────────────────────────────┐
│                    UYGULAMA BAŞLANGIÇ                       │
├─────────────────────────────────────────────────────────────┤
│  Singleton Instance (IService)                              │
│  ════════════════════════════════════════════════════════   │
│  Tek instance, tüm request'lerde aynı ID                    │
├─────────────────────────────────────────────────────────────┤
│  Request 1 (Endpoint Scope)                                 │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ Scoped Instance (IRepo, ILogic, IMogic)             │    │
│  │ → Bu scope içinde hep aynı ID                       │    │
│  │                                                     │    │
│  │ Transient Instance (IHelper)                        │    │
│  │ → Her resolve'da yeni ID                            │    │
│  └─────────────────────────────────────────────────────┘    │
├─────────────────────────────────────────────────────────────┤
│  Request 2 (Yeni Endpoint Scope)                            │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ Scoped Instance → Yeni ID (farklı scope)            │    │
│  │ Transient Instance → Yeni ID (her zaman)            │    │
│  │ Singleton → Aynı ID (uygulama boyunca)              │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

## Uygulamayı Çalıştırma

```python
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

**Hot Reload ile çalıştırma:**

```python
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        workers=4,
        log_level="debug"
    )
```

> **Not:** IDLE editörde çalıştırırken string formatı (`"main:app"`) sorun çıkarabilir.
Doğrudan `app` objesi kullanılmalıdır.

## Test Endpoint'leri

| Endpoint    | Test Senaryosu                        |
|-------------|---------------------------------------|
| `/test1111` | Endpoint statement davranışı          |
| `/test2222` | Explicit scope (with bloğu)           |
| `/test3333` | Çoklu Explicit scope (with bloğu)     |
| `/test4444` | Nested fonksiyon scope davranışı      |
| `/test5555` | Endpoint statement devamı             |

## Sonuç

`py_autowired` sistemi, Python'da clean architecture ve dependency injection prensiplerine
uygun geliştirme yapmanızı sağlar. Soyut arayüzler üzerinden kayıt yaparak
loosely coupled (gevşek bağlı) bir mimari elde edersiniz.
FastAPI'nin lifespan özelliği ile entegre edilerek request bazlı scope yönetimi kolayca sağlanır.
