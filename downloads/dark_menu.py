#!/usr/bin/env python3
import os
import subprocess
import sys
import time

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def main_menu():
    while True:
        clear_screen()
        print("==================================================")
        print("          DARKOS - CENTRAL DE CONTROLE TOTAL     ")
        print("==================================================")
        print(" [1] Iniciar Dark Gemini (dark_brendon.py)")
        print(" [2] Iniciar Servidor Web PTY + Túnel (start_tunnel)")
        print(" [3] Ver status dos serviços ativos")
        print(" [4] Parar todos os serviços (Web / Túnel)")
        print(" [5] Abrir editor nano no dark_remote_web.py")
        print(" [6] Atualizar repositório (Git Pull & Push)")
        print(" [7] Ver links ativos dos túneis (logs)")
        print(" [8] Sair")
        print("==================================================")
        
        choice = input("Digite a opção desejada [1-8]: ").strip()
        
        if choice == "1":
            print("\nIniciando Dark Gemini...")
            os.system("python3 dark_brendon.py")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "2":
            print("\nIniciando Servidor Web e Túnel SSH...")
            os.system("./start_dark_tunnel.sh")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "3":
            print("\nVerificando processos ativos...")
            print("--- Servidor Web ---")
            os.system("pgrep -fa dark_remote_web.py || echo 'Parado'")
            print("--- Túnel SSH ---")
            os.system("pgrep -fa localhost.run || echo 'Parado'")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "4":
            print("\nParando todos os serviços...")
            os.system("pkill -f dark_remote_web.py")
            os.system("pkill -f 'ssh.*localhost.run'")
            print("Serviços encerrados com sucesso!")
            time.sleep(1.5)
            
        elif choice == "5":
            print("\nAbrindo editor nano...")
            os.system("nano dark_remote_web.py")
            
        elif choice == "6":
            print("\nSincronizando com o GitHub...")
            os.system("git pull origin main")
            os.system("git status")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "7":
            print("\n--- Logs do Túnel SSH ---")
            if os.path.exists("../ssh_tunnel.log"):
                os.system("tail -n 20 ../ssh_tunnel.log")
            else:
                print("Nenhum log encontrado ainda.")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "8":
            print("\nSaindo do DarkOS. Até logo!")
            sys.exit(0)
        else:
            input("\nOpção inválida! Pressione Enter para tentar novamente...")

if __name__ == "__main__":
    main_menu()
