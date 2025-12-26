# py_autowired.py - Sınırsız derinlik destekli versiyon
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

def _get_module_depth_info(module_name: str) -> dict:
    """Modül derinlik bilgilerini hesapla"""
    parts = module_name.split('.')
    return {
        'full_name': module_name,
        'parts': parts,
        'depth': len(parts),
        'package_tree': ['.'.join(parts[:i+1]) for i in range(len(parts))]
    }

def _calculate_module_similarity(mod1: str, mod2: str) -> int:
    """İki modül arasındaki benzerlik skorunu hesapla (ortak paket seviyesi)"""
    parts1 = mod1.split('.')
    parts2 = mod2.split('.')
    
    common_depth = 0
    for i in range(min(len(parts1), len(parts2))):
        if parts1[i] == parts2[i]:
            common_depth += 1
        else:
            break
    
    return common_depth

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
    """
    Geliştirilmiş: Sınırsız derinlikte en iyi kayıt seç.
    Öncelik sırası:
    1. Aynı modül
    2. En çok ortak pakete sahip modül
    3. En derin (spesifik) modül
    4. İlk kayıt
    """
    if not regs:
        return None
    
    if not ctx_module:
        return regs[0]
    
    ctx_info = _get_module_depth_info(ctx_module)
    scored_regs = []
    
    for reg in regs:
        it = reg.implementation_type or reg.service_type
        reg_module = getattr(it, "__module__", "")
        
        if not reg_module:
            scored_regs.append((reg, -1, 0))
            continue
            
        reg_info = _get_module_depth_info(reg_module)
        
        # Skor hesaplama
        if reg_module == ctx_module:
            score = 1000  # Aynı modül en yüksek öncelik
        else:
            # Ortak paket derinliği
            common_depth = _calculate_module_similarity(ctx_module, reg_module)
            # Modül derinliği (daha spesifik olanlar tercih edilir)
            module_depth = reg_info['depth']
            score = common_depth * 10 + module_depth
            
        scored_regs.append((reg, score, reg_info['depth']))
        
        print(f"    📊 {it.__name__} ({reg_module}): skor={score}, ortak_derinlik={_calculate_module_similarity(ctx_module, reg_module)}")
    
    # En yüksek skora göre sırala
    scored_regs.sort(key=lambda x: (x[1], x[2]), reverse=True)
    
    selected = scored_regs[0][0]
    selected_type = selected.implementation_type or selected.service_type
    print(f"    ✨ Seçilen: {selected_type.__name__} (modül: {getattr(selected_type, '__module__', 'unknown')})")
    
    return selected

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
            
            print(f"  🔎 Aranan: '{base}' -> normalized: '{normalized_base}' (sınıf: {cls.__name__}, modül: {cls.__module__})")
            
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
            
            print(f"  🔎 Post-init aranan: '{base}' -> normalized: '{normalized_base}' (sınıf: {cls.__name__}, modül: {cls.__module__})")
            
            reg = _pick_best_registration(name_map.get(normalized_base, []), cls.__module__)
            if not reg:
                print(f"    ❌ '{normalized_base}' için kayıt bulunamadı")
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

def _import_module_safely(dotted_name: str, file_path: str) -> bool:
    """Modülü güvenli şekilde import et, hataları detaylı logla"""
    try:
        importlib.import_module(dotted_name)
        return True
    except ImportError as e:
        print(f"    ⚠️ Import hatası ({dotted_name}): {e}")
        return False
    except Exception as e:
        print(f"    ❌ Beklenmeyen hata ({dotted_name}): {e}")
        return False

def _discover_and_load_modules(root: Path) -> int:
    """Tüm modülleri keşfet ve yükle - sınırsız derinlik"""
    print("\n📂 Modül keşfi başlatılıyor...")
    
    main_mod = sys.modules.get("__main__")
    main_path = Path(getattr(main_mod, "__file__", "")).resolve() if (main_mod and getattr(main_mod, "__file__", None)) else None
    
    py_files = glob.glob(str(root / "**" / "*.py"), recursive=True)
    loaded = 0
    total_files = 0
    
    for py_file in py_files:
        p = Path(py_file).resolve()
        
        # Atlama koşulları
        if (p.name == "__init__.py" or 
            p.stem.startswith("__") or 
            "auto_injector" in p.stem or 
            "py_autowired" in p.stem or 
            (main_path and p == main_path)):
            continue
            
        total_files += 1
        
        try:
            rel = p.relative_to(root)
            dotted = ".".join(rel.with_suffix("").parts)
            
            print(f"  📄 Yükleniyor: {dotted} ({rel})")
            
            if _import_module_safely(dotted, str(p)):
                loaded += 1
                print(f"    ✅ Başarılı")
            
        except Exception as e:
            print(f"    ❌ Modül yolu hatası ({p}): {e}")
    
    print(f"📊 Modül yükleme özeti: {loaded}/{total_files} başarılı")
    return loaded

def auto_inject(container, root_dir: str | None = None):
    """Auto injection işlemi - Sınırsız derinlik destekli."""
    print("\n🚀 Auto injection başlatılıyor (Sınırsız Derinlik)...")
    print("=" * 60)

    if root_dir is None:
        current_dir = os.path.dirname(os.path.abspath(__file__))
    else:
        current_dir = root_dir

    root = Path(current_dir).resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    print(f"🏠 Kök dizin: {root}")

    # Modülleri yükle
    loaded_count = _discover_and_load_modules(root)

    # İsim haritasını oluştur
    name_map = _build_name_map_from_container(container)

    # Sınıfları patch'le
    print("\n🔧 Sınıf patch'leme işlemi...")
    patched = 0
    
    for mod_name, mod in list(sys.modules.items()):
        if not hasattr(mod, "__file__") or not mod.__file__:
            continue
            
        mod_path = Path(mod.__file__).resolve()
        if not _is_rel_to(mod_path, root):
            continue

        mod_info = _get_module_depth_info(mod_name)
        print(f"  📦 Modül: {mod_name} (derinlik: {mod_info['depth']})")

        for cls_name, cls in inspect.getmembers(mod, inspect.isclass):
            if getattr(cls, "__module__", None) != mod.__name__:
                continue
                
            _patch_setattr(cls, container, name_map)
            _patch_init(cls, container, name_map)
            patched += 1
            print(f"    ✅ {cls.__name__} sınıfı patch'lendi")

    print(f"\n✨ İşlem tamamlandı!")
    print(f"📊 Sonuç: {loaded_count} modül yüklendi, {patched} sınıf patch'lendi.")
    print("=" * 60 + "\n")
    return patched
