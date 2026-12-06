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
        print("         DARKOS - CENTRAL DE CONTROLE TOTAL      ")
        print("==================================================")
        print(" [1] Iniciar Dark Gemini (dark_brendon.py)")
        print(" [2] Iniciar Servidor Web PTY + Túnel (start_tunnel)")
        print(" [3] Executar DarkShell Customizado (dark_shell.py)")
        print(" [4] Ativar Dark OTG Shield (Proteção de Pendrive)")
        print(" [5] Gerar Container Mestre para SSD / Backup")
        print(" [6] Ver status dos serviços ativos")
        print(" [7] Parar todos os serviços (Web / Túnel)")
        print(" [8] Abrir editor nano no dark_remote_web.py")
        print(" [9] Atualizar repositório (Git Pull & Push)")
        print(" [10] Ver links ativos dos túneis (logs)")
        print(" [11] Sair")
        print("==================================================")
        
        choice = input("Digite a opção desejada [1-11]: ").strip()
        
        if choice == "1":
            print("\nIniciando Dark Gemini...")
            os.system("python3 dark_brendon.py")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "2":
            print("\nIniciando Servidor Web e Túnel SSH...")
            os.system("./start_dark_tunnel.sh")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "3":
            print("\nIniciando DarkShell...")
            shell_path = "../dark_system_active/dark_shell.py"
            if os.path.exists(shell_path):
                os.system(f"python3 {shell_path}")
            else:
                print("Arquivo dark_shell.py não encontrado no caminho padrão.")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "4":
            print("\nIniciando Dark OTG Shield (Monitor de Pendrive)...")
            shield_path = "../dark_system_active/dark_otg_shield.py"
            if os.path.exists(shield_path):
                os.system(f"python3 {shield_path}")
            else:
                print("Arquivo dark_otg_shield.py não encontrado.")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "5":
            print("\nGerando Container Mestre para SSD...")
            packager_path = "../utils/dark_ssd_packager.py"
            if os.path.exists(packager_path):
                os.system(f"python3 {packager_path}")
            else:
                print("Arquivo dark_ssd_packager.py não encontrado.")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "6":
            print("\nVerificando processos ativos...")
            print("--- Servidor Web ---")
            os.system("pgrep -fa dark_remote_web.py || echo 'Parado'")
            print("--- Túnel SSH ---")
            os.system("pgrep -fa localhost.run || echo 'Parado'")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "7":
            print("\nParando todos os serviços...")
            os.system("pkill -f dark_remote_web.py")
            os.system("pkill -f 'ssh.*localhost.run'")
            print("Serviços encerrados com sucesso!")
            time.sleep(1.5)
            
        elif choice == "8":
            print("\nAbrindo editor nano...")
            os.system("nano dark_remote_web.py")
            
        elif choice == "9":
            print("\nSincronizando com o GitHub...")
            os.system("git pull origin main")
            os.system("git status")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "10":
            print("\n--- Logs do Túnel SSH ---")
            if os.path.exists("../ssh_tunnel.log"):
                os.system("tail -n 20 ../ssh_tunnel.log")
            else:
                print("Nenhum log encontrado ainda.")
            input("\nPressione Enter para voltar ao menu...")
            
        elif choice == "11":
            print("\nSaindo do DarkOS. Até logo!")
            sys.exit(0)
        else:
            input("\nOpção inválida! Pressione Enter para tentar novamente...")

if __name__ == "__main__":
    main_menu()
