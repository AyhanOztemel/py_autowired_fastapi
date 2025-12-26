from abc import ABC, abstractmethod

class IRepo(ABC):
    @abstractmethod
    def fetch(self) -> str:
        raise NotImplementedError

class Repo(IRepo):
    def __init__(self):
        self.logic_instance=None
        self.mogic_instance=None
        print("Service  init--->self.logic_instance--->id:",id(self.logic_instance))
        print("Service  init--->self.mogic_instance--->id:",id(self.mogic_instance))
        print("Service Implementation ctor")
        print("Repo  Implementation ctor")
    def fetch(self) -> str:
        self.logic_instance.logic_control()
        self.mogic_instance.mogic_control()
        return "RepoImpl.fetch → veri"
