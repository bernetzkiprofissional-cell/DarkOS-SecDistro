#!/usr/bin/env python3
import os
import sys

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def main_menu():
    while True:
        clear_screen()
        print("==================================================")
        print("           DARKOS SEC-DISTRO LAUNCHER             ")
        print("==================================================")
        print("  [1] DarkOS Shell (Custom Commands & Aliases)")
        print("  [2] OTG Shield (Monitor & Block External Drives)")
        print("  [3] OTG Cryptographic Vault (Lock/Unlock Assets)")
        print("  [4] SSD Master Packager (Build Secure Container)")
        print("  [5] Multi-Platform SSD Loader (Decrypt & Boot)")
        print("  [6] Kernel Audit & Storage Status")
        print("  [0] Sair / Exit")
        print("==================================================")
        
        choice = input("[?] Selecione uma opção [0-6]: ").strip()
        
        if choice == "1":
            print("[*] Iniciando DarkOS Shell...")
            os.system(sys.executable + " core/dark_shell.py")
        elif choice == "2":
            print("[*] Iniciando OTG Shield...")
            os.system(sys.executable + " utils/dark_otg_shield.py")
        elif choice == "3":
            print("[*] Iniciando Cofre OTG...")
            os.system(sys.executable + " utils/dark_otg_shield.py") # ou ferramenta de cifra
            input("\nPressione ENTER para voltar ao menu...")
        elif choice == "4":
            print("[*] Iniciando SSD Packager...")
            os.system(sys.executable + " utils/dark_ssd_packager.py")
            input("\nPressione ENTER para voltar ao menu...")
        elif choice == "5":
            print("[*] Iniciando SSD Loader...")
            os.system(sys.executable + " core/dark_loader.py")
            input("\nPressione ENTER para voltar ao menu...")
        elif choice == "6":
            print("[*] Executando Auditoria do Kernel...")
            if os.path.exists("kernel/dark_os_kernel.py"):
                os.system(sys.executable + " kernel/dark_os_kernel.py")
            else:
                print("[!] dark_os_kernel.py não encontrado.")
            input("\nPressione ENTER para voltar ao menu...")
        elif choice == "0":
            print("Encerrando DarkOS Launcher. Até logo.")
            break
        else:
            print("[!] Opção inválida. Tente novamente.")
            input("\nPressione ENTER para continuar...")

if __name__ == "__main__":
    main_menu()
