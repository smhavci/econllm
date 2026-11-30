"""Betiklerin 'src/' altindaki paketi kurulum gerektirmeden bulmasini saglar.

Her betik ilk satirda 'import _ortam' yapar. (macOS'ta sanal ortamdaki .pth dosyasi
gizli isaretlenince Python onu atliyor; bu yuzden yola acikca ekliyoruz.)
"""
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
SRC = str(KOK / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)
