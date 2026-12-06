#!/usr/bin/env python3
import os
import sys
import zipfile
import hashlib
import getpass

CONTAINER_NAME = "DarkOS_SSD_Master_Container.dark"
ACTIVE_DIR = "dark_system_active"

def find_container():
    if os.path.exists(CONTAINER_NAME):
        return CONTAINER_NAME
    
    search_paths = ["/media", "/mnt", "/run/media", "D:\\", "E:\\", "F:\\", "G:\\"]
    for base in search_paths:
        if os.path.exists(base):
            try:
                for root, dirs, files in os.walk(base):
                    if CONTAINER_NAME in files:
                        return os.path.join(root, CONTAINER_NAME)
            except Exception:
                pass
    return None

def pack_container(container_path, key):
    print("[*] Sincronizando e criptografando alterações de volta para o SSD...")
    temp_zip = "temp_sync.zip"
    
    # Compactar a pasta ativa
    with zipfile.ZipFile(temp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        for foldername, subfolders, filenames in os.walk(ACTIVE_DIR):
            for filename in filenames:
                filepath = os.path.join(foldername, filename)
                arcname = os.path.relpath(filepath, ACTIVE_DIR)
                zf.write(filepath, arcname)
                
    with open(temp_zip, "rb") as f:
        data = f.read()
        
    os.remove(temp_zip)
    
    # Criptografar com a mesma chave (XOR simétrico avançado)
    encrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(data))
    
    with open(container_path, "wb") as f:
        f.write(b"DARKSSD1")
        f.write(encrypted)
        
    print("[+] Sincronização concluída! Suas alterações estão salvas e criptografadas no SSD.")

def main():
    print("==================================================")
    print("     DARKOS SYNC LOADER (PC <-> SSD <-> MOBILE)   ")
    print("==================================================")
    
    container_path = find_container()
    if not container_path:
        print(f"[!] Container '{CONTAINER_NAME}' não encontrado.")
        path_input = input("[?] Digite o caminho exato do container no SSD: ").strip()
        if os.path.exists(path_input):
            container_path = path_input
        else:
            print("[x] Caminho inválido. Encerrando.")
            sys.exit(1)
            
    print(f"[+] SSD Container localizado em: {container_path}")
    passphrase = getpass.getpass("[?] Digite sua Chave Mestra do DarkOS: ")
    
    salt = b"DARKOS_SSD_MASTER_SALT_2026"
    key = hashlib.pbkdf2_hmac('sha512', passphrase.encode(), salt, 50000)
    
    try:
        # Descriptografar e extrair para ambiente de trabalho
        with open(container_path, "rb") as f:
            header = f.read(8)
            if header != b"DARKSSD1":
                print("[x] KERNEL PANIC: Assinatura do container inválida.")
                sys.exit(1)
            encrypted = f.read()
            
        decrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(encrypted))
        
        temp_zip = "temp_dark_extract.zip"
        with open(temp_zip, "wb") as f:
            f.write(decrypted)
            
        if not os.path.exists(ACTIVE_DIR):
            os.makedirs(ACTIVE_DIR)
            
        with zipfile.ZipFile(temp_zip, 'r') as zf:
            zf.extractall(ACTIVE_DIR)
            
        os.remove(temp_zip)
        print("[+] Ambiente descriptografado e carregado na RAM/Workspace.")
        print("[+] Iniciando o DarkOS Shell...\n")
        
        # Executar o shell na pasta ativa
        current_dir = os.getcwd()
        os.chdir(ACTIVE_DIR)
        os.system(sys.executable + " dark_shell.py")
        os.chdir(current_dir)
        
        # Ao sair do shell, pergunta se deseja salvar alterações de volta no SSD
        choice = input("\n[?] Deseja salvar e sincronizar todas as alterações de volta para o SSD? [S/n]: ").strip().lower()
        if choice != 'n':
            pack_container(container_path, key)
        else:
            print("[!] Alterações descartadas desta sessão.")
            
    except Exception as e:
        print(f"[x] Erro durante a sessão: {e}")

if __name__ == "__main__":
    main()
