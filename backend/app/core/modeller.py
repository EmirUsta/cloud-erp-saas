from __future__ import annotations

import importlib
import importlib.util
import pkgutil

import app.modules as modules_paketi

MODULLER_PAKETI = modules_paketi.__name__


def _modul_yuklenemedi(ad: str) -> None:
    raise ImportError(f"modül yüklenemedi: {ad}")


def tum_modelleri_yukle() -> None:
    for modul in pkgutil.iter_modules(modules_paketi.__path__):
        ad = f"{MODULLER_PAKETI}.{modul.name}.models"
        if importlib.util.find_spec(ad) is not None:
            importlib.import_module(ad)


def tum_isleyicileri_yukle() -> None:
    for modul in pkgutil.walk_packages(
        modules_paketi.__path__, prefix=f"{MODULLER_PAKETI}.", onerror=_modul_yuklenemedi
    ):
        importlib.import_module(modul.name)
