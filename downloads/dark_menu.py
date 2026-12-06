#!/usr/bin/env python3
import os
import subprocess
import sys

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def main_menu():
    while True:
        clear_screen()
        print("========================================")
        print("          DARKOS - CENTRAL DE MENU        ")
        print("========================================")
        print(" [1] Iniciar Dark Gemini (dark_brendon.py)")
        print(" [2] Iniciar Servidor Web + Túnel Público")
        print(" [3] Parar todos os serviços ativos (Web/Túnel)")
        print(" [4] Atualizar repositório (Git Pull & Push)")
        print(" [5] Sair")
        print("========================================")
        
        choice = input("Digite a opção desejada [1-5]: ").strip()
        
        if choice == "1":
            print("\nIniciando Dark Gemini...")
            os.system("python3 dark_brendon.py")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "2":
            print("\nIniciando Servidor Web e Túnel SSH...")
            os.system("~/start_dark_tunnel.sh")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "3":
            print("\nParando serviços...")
            os.system("pkill -f dark_remote_web.py")
            os.system("pkill -f 'ssh.*localhost.run'")
            print("Serviços parados com sucesso!")
            time.sleep(1)
            
        elif choice == "4":
            print("\nAtualizando com o GitHub...")
            os.system("git pull origin main")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "5":
            print("\nSaindo do DarkOS. Até logo!")
            sys.exit(0)
        else:
            input("\nOpção inválida! Pressione Enter para tentar novamente...")

if __name__ == "__main__":
    import time
    main_menu()
