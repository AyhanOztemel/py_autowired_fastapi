from abc import ABC, abstractmethod
class IService(ABC):
    @abstractmethod
    def run(self) -> None:
        raise NotImplementedError
