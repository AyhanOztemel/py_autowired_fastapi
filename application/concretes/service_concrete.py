
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))
from application.abstracts.service_interface import IService
class Service(IService):
    def __init__(self):
        self.repo_instance = None
        
    def run(self,param) -> None:
        print(f"ServiceType.run → ImplementationType çalıştı--->{param}")
        print("*********************",self.repo_instance.fetch()) 
