from abc import ABC, abstractmethod

class ILogic(ABC):
    @abstractmethod
    def logic_control(self) -> str:
        raise NotImplementedError
class IMogic(ABC):
    @abstractmethod
    def mogic_control(self) -> str:
        raise NotImplementedError

class Logic(ILogic):
    def __init__(self):
        print("Logic Implementation ctor")
    def logic_control(self) -> str:
        print("logic_control method çalıştı")

class Mogic(IMogic):
    def __init__(self):
        print("--->mogic Implementation ctor")
    def mogic_control(self) -> str:
        print("--->mogic_control method çalıştı")
