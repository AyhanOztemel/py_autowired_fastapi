import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent))
from autowired.ioc_container import Container
from application.domainlogic.logic import ILogic,IMogic
from application.abstracts.service_interface import IService
from repository.repo import IRepo
from common.helper import IHelper
##import sys
##from pathlib import Path
##print(Path(__file__))              # .../proje/application/main.py
##print(Path(__file__).parent)       # .../proje/application
##print(Path(__file__).parent.parent)# .../proje
##Container_rrr=IContainer.__subclasses__()[0]
##container = Container_rrr(strict_interfaces=True)
# Kayıt — sadece SOYUT
#container = Container(strict_interfaces=False)  # True yaparsan somut kayda izin vermez
#Container_rrr(strict_interfaces=False)

container = Container( strict_interfaces= False)

#Container._instance = container  # 👈 Eğer ioc_container bağımsız kullanlılacaksa
                                 #resolve yerine static provider method kullanmak istedğimizde
                                 #resolve her seferinde container instance oluşturmak zorunda 
class Record_Register():
    def __init__(self):

        container.register_singleton(IService)   # → Service otomatik bulunur
        container.register_scoped(IRepo)         # → RepoImpl otomatik bulunur
        container.register_transient(IHelper)    # → Helper otomatik bulunur
        container.register_transient(ILogic)        # → Logic otomatik bulunur
        container.register_scoped(IMogic)        # → Mogic otomatik bulunur

