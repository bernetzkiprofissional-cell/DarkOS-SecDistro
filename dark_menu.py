#!/usr/bin/env python3
import os
import sys

def main():
    print("========================================")
    print("      DARKOS CENTRAL MASTER MENU        ")
    print("========================================")
    menu_path = os.path.join(os.path.dirname(__file__), "core", "dark_menu.py")
    if os.path.exists(menu_path):
        os.system(f"{sys.executable} {menu_path}")
    else:
        print(f"[!] Menu não encontrado em {menu_path}")

if __name__ == "__main__":
    main()
