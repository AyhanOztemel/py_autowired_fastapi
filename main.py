
import os
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent))

from fastapi import FastAPI,APIRouter, Depends, Request, HTTPException, Body
from typing import Dict, Any
from contextlib import asynccontextmanager

from autowired.py_autowired import auto_inject
from registe.register import container,Record_Register
#from registe.register import Container._instance,Record_Register



# Controller sınıfınız (main.py'deki ile aynı)
class Controller:
    def __init__(self):
        self.service_instance = None
        self.repo_instance = None
        self.helper_instance = None
        self.logic_instance = None
        self.mogic_instance = None
        
    def get_summary(self):
        
        return {
            "service_name": self.service_instance.__class__.__name__,
            "service_id": id(self.service_instance),
            "repo_name": self.repo_instance.__class__.__name__,
            "repo_id": id(self.repo_instance),
            "helper_name": self.helper_instance.__class__.__name__,
            "helper_id": id(self.helper_instance),
            "logic_name": self.logic_instance.__class__.__name__,
            "logic_id": id(self.logic_instance),
            "mogic_name": self.mogic_instance.__class__.__name__,
            "mogic_id": id(self.mogic_instance)
        }

    def call_all_methods(self):
        results = {
            "service": {
                "name": self.service_instance.__class__.__name__,
                "method": "run()",
                "status": "OK",
                "result": self.service_instance.run("py_autowired çalıştı")
            },
            "repo": {
                "name": self.repo_instance.__class__.__name__,
                "method": "fetch()",
                "status": "OK",
                "result": self.repo_instance.fetch()
            },
            "helper": {
                "name": self.helper_instance.__class__.__name__,
                "method": "assist()",
                "status": "OK",
                "result": self.helper_instance.assist()
            },
            "logic": {
                "name": self.logic_instance.__class__.__name__,
                "method": "logic_control()",
                "status": "OK",
                "result": self.logic_instance.logic_control()
            },
            "mogic": {
                "name": self.mogic_instance.__class__.__name__,
                "method": "mogic_control()",
                "status": "OK",
                "result": self.mogic_instance.mogic_control()
            }
        }
        return results
    
# 1. LIFESPAN: auto_inject işlemini uygulama başında bir kez yapıyoruz
# fastapi'de LİFESPAN oluşturmazsak maalesef instance'lar None oluyor
@asynccontextmanager
async def lifespan(app: FastAPI):
    Record_Register()
    #auto_inject(Container._instance)
    auto_inject(container)
    print("Lifespan: Bağımlılıklar bağlandı")
    app.state.container = container # ✅ with scope kullanımı için Container'ı kaydet
    #IoC container içindeki create_scope() methodu üzerinden with ile scope oluşturmak için

    #ALTERNATİF_1:Container._instance sigleton benzeri ama global static bir instance oluşuyor uygulamanın her yerinden erişilebilir
    #app.state.container = Container._instance  # ✅ with scope kullanımı için Container'ı kaydet hep aynı static'miş gibi instance kullanmak için

    #ALTERNATİF_2: app.state fastapi uygulaması içinde kullanılabilir singleton instance yaratıyor. IoCContainer singleton olmak zorunda
    #olmak zorunda çünkü register içinde container'e kayıtlı instance için class'lar var. Yeni container instance yeni register gerektirir. 
    #app.state.controller_instance = Controller()     

    yield

app = FastAPI(lifespan=lifespan)                    

# ==================== DEPENDENCY FUNCTIONS ====================
def get_controller_instance(request: Request)-> Controller:
    print("DEBUG:request.app.state.controller_instance----->",request.app.state.controller_instance)
    return request.app.state.controller_instance

# --- ENDPOINT TESTLERİ ---
aciklama= [ 
            "# Singleton olarak register edilen class instance'ları: Tüm uygulama boyunca aynı ID ile instance üretilir.",
            "# Transientolarak register edilen class instance'ları: Her instance'da farklı ID ile instance üretilir.",
            "# scoped olarak register edilen class instance'ları: Her endpoint tek scope kabul edildiği için aynı ID ile instance üretilir.",
            ]


@app.get("/test1111")
async def test_1111():#controller_instance: Controller = Depends(get_controller_instance)
    c6 = Controller()
    c10 = Controller()  # ✅ YENİ INSTANCE - transient farklı olmalı
    """Top-Level Statement Davranışı (c6, c10)"""
    return {
        "aciklama": aciklama,
        "c6": c6.get_summary(),
        "c10": c10.get_summary(),
        "c6 method çağrısı": c6.call_all_methods(),
        "c10 method çağrısı": c10.call_all_methods(),
        "is_same_repo": id(c6.repo_instance) == id(c10.repo_instance)
        
    }

@app.get("/test2222")
async def test_2222(request: Request):  # ✅ Bu parametreyi ekle
    """Explicit Scope: with container.create_scope() (c1, c2)"""
    container = request.app.state.container  # ✅ Sonra container'a eriş
    with container.create_scope():
        c1 = Controller()
        c2 = Controller()
        return {
            "aciklama": aciklama,
            "endpoint'e özel":["# normalde with scope endpoint scope'u override(ezer) eder",
            "# fakat burada with kullanılmış yada kullanılmamış fark etmez ",
            "# zaten her endpoint bir scope'dur burada tek with bloğu olduğu için  anlam ifade etmiyor"],
            "c1": c1.get_summary(), 
            "c2": c2.get_summary(),
            "c1_repo": id(c1.repo_instance),
            "c2_repo": id(c2.repo_instance),
            "is_scoped_same": id(c1.repo_instance) == id(c2.repo_instance),
            "is_transient_different": id(c1.helper_instance) != id(c2.helper_instance)
        }

@app.get("/test3333")
async def test_3333(request: Request):  # ✅ Bu parametreyi ekle
    """Explicit Scope: with container.create_scope() (c1, c2)"""
    container = request.app.state.container  # ✅ Sonra container'a eriş
    #IoC container içindeki create_scope() methodu üzerinden with ile scope oluşturuluyor
    with container.create_scope():
        c3 = Controller()  
        id3 = id(c3.repo_instance)
        id5 = id(c3.mogic_instance)
    
    with container.create_scope():
        c4 = Controller() 
        id4 = id(c4.repo_instance)
        id6 = id(c4.mogic_instance)
    return {
        "aciklama": aciklama,
        "endpoint'e özel":["# with scope endpoint scope'u override(ezer) eder",
        "# register'a scoped olarak register edilen class'lar instance'ları",
        "# her with bloğu ayrı scope olduğu için farklı id ile scoped instance oluşturur"],
        "c3_repo": id3,
        "c4_repo": id4,
        "c3_mogic": id5,
        "c4_mogic": id6,
        "are_different": id3 != id4
    }

@app.get("/test4444")
async def test_4444():
    """Function Scope: İç içe fonksiyonlar (c7, c8, c9, c13, c14, c15)"""
   
    results = {}
    def scope():
        c7 = Controller(); c8 = Controller(); c9 = Controller()
        results["c7_repo"] = id(c7.repo_instance)
        results["c8_repo"] = id(c8.repo_instance)
        results["c7_mogic"] = id(c7.mogic_instance)
        results["c8_mogic"] = id(c8.mogic_instance)
        
        def scope2():
            c13 = Controller(); c14 = Controller(); c15 = Controller()
            results["c13_repo"] = id(c13.repo_instance)
            results["c15_repo"] = id(c15.repo_instance)
            results["c13_mogic"] = id(c13.mogic_instance)
            results["c15_mogic"] = id(c15.mogic_instance)
            
        scope2()
    
    scope()
    return  {"aciklama": aciklama,
            "endpoint'e özel":["# Dosyanızdaki c7, c8, c13, c15 arası tüm instance'lar aynı id'e sahip",
            " # nested yani iç içe fonksiyon yapıları tek scope olarak kabul edilir",
            " # register'a scoped olarak register edilen class'lar instance'ları aynı",
            " # id ile üretilir"],
            "result":results}


"""
Top-level’da oluşturulan Controller’lar, DI çalışmadan önce yaratıldığı
için içleri inject edilmez;
tüm alanlar None olur ve id(None) tek olduğu için bütün id’ler aynı görünür.
Uygulama import edilirken çalışır
lifespan() henüz çalışmamıştır
Yani:auto_inject(Container._instance) daha çağrılmamıştır."""

#Top-Level Statement instance (c11, c12)
c11 = Controller()
c12 = Controller()

@app.get("/test5555")
async def test_5555():  
    return {
        
        "c11-id":id(c11), 
        "c12-id":id(c12),
        "c11_repo": id(c11.repo_instance), # NoneType
        "c12_repo": id(c12.repo_instance), # NoneType
        "c11_mogic": id(c11.mogic_instance), # NoneType
        "c12_mogic": id(c12.mogic_instance), # NoneType
        "c11": c11.get_summary(), # NoneType
        "c12": c12.get_summary(), # NoneType
        "is_same": id(c11.repo_instance) == id(c12.repo_instance)}


#Bu şekil kullanımda yani "import uvicorn" ile birlikte idle editör ile run
# edildiğinde swagger aktifleşiyor çalışıyor
if __name__ == "__main__":
   import uvicorn
   uvicorn.run(app, host="0.0.0.0", port=8000)

   
##if __name__ == "__main__":
##    uvicorn.run("py_autowired_fastapi.main:app", reload=True)
#, reload=True --->kullanımda da idle editör ile run edildiğinde swagger aktifleşmiyor çalışıyor
#concole(CMD veya powershell) üzerinden uvicorn main:appp --reload ile run etmek gerekiyor

#Bu şkil kullanımda da idle  editor üzerineden run edildiğinde swagger aktifleşmiyor çalışıyor
#concole(CMD veya powershell) üzerinden uvicorn main:appp --reload ile run etmek gerekiyor
##if __name__ == "__main__":
##    uvicorn.run(
##        "main:app",        # string olarak da verebilirsin (reload için gerekli)
##        host="0.0.0.0",
##        port=8000,
##        reload=True,       # hot reload
##        workers=4,         # multi-process
##        log_level="debug"
##    )








    
