from abc import ABC, abstractmethod

class IHelper(ABC):
    @abstractmethod
    def assist(self) -> str:
        raise NotImplementedError

class Helper(IHelper):
    def __init__(self):
        print("Helper Implementation ctor")
    def assist(self) -> None:
        print("Helper.assist → yardım edildi")
