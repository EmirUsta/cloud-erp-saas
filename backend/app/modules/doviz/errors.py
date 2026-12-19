from __future__ import annotations


class DovizError(Exception):
    pass


class GecersizIstek(DovizError, ValueError):
    pass


class KurBulunamadi(DovizError):
    pass


class FirmaKuruNotFound(DovizError):
    pass


class TcmbHatasi(DovizError):
    pass
