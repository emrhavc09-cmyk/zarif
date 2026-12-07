"""Zarif'i başlatır:  pythonw main.py   (ayar penceresiyle açmak için: --ayarlar)"""
import sys

from zarif.app import run

if __name__ == "__main__":
    sys.exit(run())
