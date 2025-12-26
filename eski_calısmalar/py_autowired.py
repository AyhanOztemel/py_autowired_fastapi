# py_autowired.py - Güncellenmiş versiyon
import re, inspect, sys, importlib, os, glob
from pathlib import Path
from collections import defaultdict

# *_instance kalıbı: küçük harfle başlayıp *_instance ile bitmeli
_DEF_ATTR_RE = re.compile(r'^[a-z][a-z0-9_]*_instance$')

def _norm(s: str) -> str:
    return s.replace("_", "").lower()

def _is_rel_to(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except Exception:
        return False

def _build_name_map_from_container(container):
    """
    Container'dan isim haritası oluştur.
    Hem interface hem de implementation isimlerini ekle.
    """
    name_map = defaultdict(list)
    for reg in container.registrations.values():
        st = reg.service_type
        it = reg.implementation_type or st
        
        # Interface adını ekle (IService -> iservice)
        key1 = _norm(st.__name__)
        name_map[key1].append(reg)
        
        # Implementation adını da ekle (Service -> service)
        if it != st:
            key2 = _norm(it.__name__)
            name_map[key2].append(reg)
            
        # "service" gibi genel isimleri de destekle
        # IService -> service, ServiceImpl -> service
        for typ in {st, it}:
            name = typ.__name__
            # IService'den service çıkar
            if name.startswith('I') and name[1].isupper():
                generic_key = _norm(name[1:])
                name_map[generic_key].append(reg)
            # ServiceImpl'den service çıkar
            elif name.endswith('Impl'):
                generic_key = _norm(name[:-4])
                name_map[generic_key].append(reg)
                
    # Debug için
    print("\n🔍 Name map oluşturuldu:")
    for key, regs in name_map.items():
        types = [r.service_type.__name__ for r in regs]
        print(f"  '{key}' -> {types}")
    
    return name_map

def _pick_best_registration(regs, ctx_module: str):
    """Aynı paket/alt-paketten olanı tercih et; yoksa ilkini dön."""
    if not regs:
        return None
    if ctx_module:
        pkg = ctx_module.rsplit(".", 1)[0] if "." in ctx_module else ctx_module
        for reg in regs:
            it = reg.implementation_type or reg.service_type
            mod = getattr(it, "__module__", "")
            if mod == ctx_module or mod.startswith(pkg + "."):
                return reg
    return regs[0]

def _resolve_via_container(container, reg):
    """Container.resolve() çağır."""
    return container.resolve(reg.service_type)

def _patch_setattr(cls, container, name_map):
    """Eager injection: self.xxx_instance = None atandığında enjekte et."""
    if getattr(cls, "__ai_ioc_setattr__", False):
        return
    orig_setattr = getattr(cls, "__setattr__", object.__setattr__)

    def __setattr__(self, name, value):
        if value is None and _DEF_ATTR_RE.match(name):
            base = name[:-len("_instance")]
            normalized_base = _norm(base)
            
            # Debug
            # print(f"  🔎 Aranan: '{base}' -> normalized: '{normalized_base}'")
            
            reg = _pick_best_registration(name_map.get(normalized_base, []), cls.__module__)
            if reg:
                try:
                    value = _resolve_via_container(container, reg)
                    impl = (reg.implementation_type or reg.service_type).__name__
                    print(f"    ⚡ {cls.__name__}.{name} ← {impl} (eager injection)")
                except Exception as e:
                    print(f"    ⚠️ Injection hatası: {e}")
                    pass
        return orig_setattr(self, name, value)

    cls.__setattr__ = __setattr__
    cls.__ai_ioc_setattr__ = True

def _patch_init(cls, container, name_map):
    """Post-init: __init__ sonunda hâlâ None kalan *_instance alanlarını doldur."""
    if getattr(cls, "__ai_ioc_init__", False):
        return
    orig_init = getattr(cls, "__init__", None)

    def __init__(self, *args, **kwargs):
        if callable(orig_init):
            orig_init(self, *args, **kwargs)
        else:
            try:
                super(cls, self).__init__()
            except Exception:
                pass

        attrs = set(getattr(self, "__dict__", {}).keys())
        attrs.update([n for n in dir(self) if n.endswith("_instance")])

        for attr in attrs:
            if not _DEF_ATTR_RE.match(attr):
                continue
            try:
                val = getattr(self, attr)
            except Exception:
                continue
            if val is not None:
                continue

            base = attr[:-len("_instance")]
            normalized_base = _norm(base)
            reg = _pick_best_registration(name_map.get(normalized_base, []), cls.__module__)
            if not reg:
                continue
            try:
                injected = _resolve_via_container(container, reg)
                setattr(self, attr, injected)
                impl = (reg.implementation_type or reg.service_type).__name__
                print(f"    💉 {cls.__name__}.{attr} ← {impl} (post-init injection)")
            except Exception as e:
                print(f"    ⚠️ Post-init injection hatası: {e}")
                pass

    __init__.__name__ = getattr(orig_init, "__name__", "__init__")
    cls.__init__ = __init__
    cls.__ai_ioc_init__ = True

def auto_inject(container, root_dir: str | None = None):
    """Auto injection işlemi."""
    print("\n🚀 Auto injection başlatılıyor...")
    print("=" * 50)

    if root_dir is None:
        current_dir = os.path.dirname(os.path.abspath(__file__))
    else:
        current_dir = root_dir

    root = Path(current_dir).resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    main_mod = sys.modules.get("__main__")
    main_path = Path(getattr(main_mod, "__file__", "")).resolve() if (main_mod and getattr(main_mod, "__file__", None)) else None

    # Modülleri yükle
    py_files = glob.glob(os.path.join(current_dir, "**", "*.py"), recursive=True)
    loaded = 0
    for py in py_files:
        p = Path(py).resolve()
        if p.name == "__init__.py":
            continue
        stem = p.stem
        if stem.startswith("__") or "auto_injector" in stem or "py_autowired" in stem:
            continue
        if main_path and p == main_path:
            continue

        try:
            rel = p.relative_to(root)
        except Exception:
            rel = p
        dotted = ".".join(rel.with_suffix("").parts)

        try:
            importlib.import_module(dotted)
            loaded += 1
        except Exception as e:
            pass

    # İsim haritasını oluştur
    name_map = _build_name_map_from_container(container)

    # Sınıfları patch'le
    patched = 0
    for mod_name, mod in list(sys.modules.items()):
        if not hasattr(mod, "__file__") or not mod.__file__:
            continue
        mod_path = Path(mod.__file__).resolve()
        if not _is_rel_to(mod_path, root):
            continue

        for cls_name, cls in inspect.getmembers(mod, inspect.isclass):
            if getattr(cls, "__module__", None) != mod.__name__:
                continue
            _patch_setattr(cls, container, name_map)
            _patch_init(cls, container, name_map)
            patched += 1
            print(f"  ✅ {cls.__name__} sınıfı patch'lendi")

    print(f"\n✨ İşlem tamamlandı! {patched} sınıf patch'lendi.")
    print("=" * 50 + "\n")
    return patched
