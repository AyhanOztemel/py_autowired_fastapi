import inspect
from enum import Enum
from typing import Dict, Any, Type, Callable, Optional, TypeVar
from abc import ABC, ABCMeta
import contextvars   # 🔴 eklendi
from functools import wraps

def _all_concrete_subclasses(cls):
    seen, out = set(), []
    def walk(c):
        for sc in c.__subclasses__():
            if sc in seen:
                continue
            seen.add(sc)
            if not inspect.isabstract(sc):
                out.append(sc)
            walk(sc)
    walk(cls)
    return out

def _guess_impl(service_type):
    cands = _all_concrete_subclasses(service_type)
    if not cands:
        return None
    sname = service_type.__name__
    prefs = {sname.lstrip('I'), f"{sname}Impl", f"{sname}Implementation"}
    spkg = (getattr(service_type, "__module__", "") or "").split(".")[0]
    def score(c):
        name = c.__name__
        samepkg = int((getattr(c, "__module__", "") or "").split(".")[0] == spkg)
        namepref = 2 if name in prefs else 0
        return (namepref, samepkg)
    cands.sort(key=score, reverse=True)
    return cands[0]


T = TypeVar('T')

class LifetimeScope(Enum):
    SINGLETON = 1
    SCOPED = 2
    TRANSIENT = 3


class ServiceRegistration:
    def __init__(self, service_type: Type, implementation_type: Optional[Type] = None,
                 factory: Optional[Callable] = None, scope: LifetimeScope = LifetimeScope.TRANSIENT):
        self.service_type = service_type
        self.implementation_type = implementation_type or service_type
        self.factory = factory
        self.scope = scope
        self.instance = None  # sadece SINGLETON için kullanılacak


class ScopeManager:
    def __init__(self):
        self.scoped_instances: Dict[Type, Any] = {}

    def get_or_create_instance(self, registration: ServiceRegistration, container) -> Any:
        if registration.service_type not in self.scoped_instances:
            self.scoped_instances[registration.service_type] = container._create_instance(registration)
        return self.scoped_instances[registration.service_type]

    def dispose(self):
        for instance in self.scoped_instances.values():
            if hasattr(instance, 'dispose') and callable(instance.dispose):
                instance.dispose()
        self.scoped_instances.clear()


class Container:
    def __init__(self, strict_interfaces: bool = False):
        self.registrations: Dict[Type, ServiceRegistration] = {}
        self.current_scope: Optional[ScopeManager] = None
        self.strict_interfaces = strict_interfaces

        # 🔴 Ambient scope: her fonksiyon çağrısı için ayrı tutulacak
        self._ambient_scope_var: contextvars.ContextVar[Optional[ScopeManager]] = \
            contextvars.ContextVar("ambient_scope_var", default=None)

    def register(self, service_type: Type, implementation_type: Type = None, 
                 scope: LifetimeScope = LifetimeScope.TRANSIENT) -> None:
        if implementation_type is None:
            if inspect.isabstract(service_type):
                impl = _guess_impl(service_type)
                if impl is None:
                    raise ValueError(f"Otomatik implementation bulunamadı: {service_type.__name__}")
                implementation_type = impl
            else:
                if self.strict_interfaces:
                    raise TypeError(f"Somut tip kaydedilemez (strict mod): {service_type.__name__}")
                implementation_type = service_type

        self.registrations[service_type] = ServiceRegistration(
            service_type=service_type,
            implementation_type=implementation_type,
            scope=scope
        )

    def register_singleton(self, service_type: Type, implementation_type: Type = None) -> None:
        self.register(service_type, implementation_type, LifetimeScope.SINGLETON)

    def register_scoped(self, service_type: Type, implementation_type: Type = None) -> None:
        self.register(service_type, implementation_type, LifetimeScope.SCOPED)

    def register_transient(self, service_type: Type, implementation_type: Type = None) -> None:
        self.register(service_type, implementation_type, LifetimeScope.TRANSIENT)

    def register_instance(self, service_type: Type, instance: Any) -> None:
        registration = ServiceRegistration(service_type=service_type, scope=LifetimeScope.SINGLETON)
        registration.instance = instance
        self.registrations[service_type] = registration

    def register_factory(self, service_type: Type, factory: Callable, scope: LifetimeScope = LifetimeScope.TRANSIENT) -> None:
        self.registrations[service_type] = ServiceRegistration(
            service_type=service_type,
            factory=factory,
            scope=scope
        )

    def create_scope(self) -> 'Scope':
        return Scope(self)

    def resolve(self, service_type: Type[T]) -> T:
        if service_type not in self.registrations:
            raise KeyError(f"Servis tipi kaydedilmemiş: {service_type.__name__}")
        
        registration = self.registrations[service_type]

        if registration.scope == LifetimeScope.SINGLETON:
            if registration.instance is None:
                registration.instance = self._create_instance(registration)
            return registration.instance

        elif registration.scope == LifetimeScope.SCOPED:
            # Önce with scope kontrol et
            scope_mgr = self.current_scope
            # Yoksa ambient scope’a bak
            if scope_mgr is None:
                scope_mgr = self._ambient_scope_var.get()
                if scope_mgr is None:
                    # İlk kez girildiyse otomatik ambient scope oluştur
                    scope_mgr = ScopeManager()
                    self._ambient_scope_var.set(scope_mgr)
            return scope_mgr.get_or_create_instance(registration, self)

        else:  # TRANSIENT
            return self._create_instance(registration)

    def _create_instance(self, registration: ServiceRegistration) -> Any:
        # SINGLETON için önceden var olan instance kullanılmalı
        if registration.scope == LifetimeScope.SINGLETON and registration.instance is not None:
            return registration.instance

        if registration.factory is not None:
            return registration.factory(self)

        implementation_type = registration.implementation_type
        if hasattr(implementation_type, '__init__'):
            sig = inspect.signature(implementation_type.__init__)
            constructor_params = {}
            for param_name, param in list(sig.parameters.items())[1:]:
                if param.annotation != inspect.Parameter.empty:
                    try:
                        constructor_params[param_name] = self.resolve(param.annotation)
                    except KeyError:
                        if param.default != inspect.Parameter.empty:
                            constructor_params[param_name] = param.default
                        else:
                            raise ValueError(
                                f"'{param_name}' parametresi için servis bulunamadı: {param.annotation}"
                            )
            return implementation_type(**constructor_params)
        return implementation_type()

    # 🔴 Fonksiyonları otomatik scope içine almak için dekoratör
    def scoped_function(self, fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            mgr = self._ambient_scope_var.get()
            created_here = False
            if mgr is None:
                mgr = ScopeManager()
                self._ambient_scope_var.set(mgr)
                created_here = True
            try:
                return fn(*args, **kwargs)
            finally:
                if created_here:
                    mgr.dispose()
                    self._ambient_scope_var.set(None)
        return wrapper


class Scope:
    def __init__(self, container: Container):
        self.container = container
        self.previous_scope = None
        self.scope_manager = ScopeManager()
    
    def __enter__(self):
        self.previous_scope = self.container.current_scope
        self.container.current_scope = self.scope_manager
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.scope_manager.dispose()
        self.container.current_scope = self.previous_scope

    def resolve(self, service_type: Type[T]) -> T:
        return self.container.resolve(service_type)
