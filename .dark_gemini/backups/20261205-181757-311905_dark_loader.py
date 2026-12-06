#!/usr/bin/env python3
import os
import sys
import zipfile
import hashlib
import getpass

CONTAINER_NAME = "DarkOS_SSD_Master_Container.dark"

def find_container():
    # Procura o container no diretório atual ou em possíveis pontos de montagem de SSDs/Pendrives
    if os.path.exists(CONTAINER_NAME):
        return CONTAINER_NAME
    
    # Caminhos comuns de montagem no Linux (Kali) e Windows
    search_paths = [
        "/media", "/mnt", "/run/media", 
        "D:\\", "E:\\", "F:\\", "G:\\"
    ]
    
    for base in search_paths:
        if os.path.exists(base):
            try:
                for root, dirs, files in os.walk(base):
                    if CONTAINER_NAME in files:
                        return os.path.join(root, CONTAINER_NAME)
            except Exception:
                pass
    return None

def main():
    print("==================================================")
    print("      DARKOS MULTI-PLATFORM LOADER (SSD BOOT)     ")
    print("==================================================")
    
    container_path = find_container()
    if not container_path:
        print(f"[!] Container '{CONTAINER_NAME}' não encontrado.")
        print("[!] Certifique-se de que o SSD está conectado via OTG/USB.")
        path_input = input("[?] Ou digite o caminho exato do container .dark: ").strip()
        if os.path.exists(path_input):
            container_path = path_input
        else:
            print("[x] Caminho inválido. Encerrando.")
            sys.exit(1)
            
    print(f"[+] Container localizado em: {container_path}")
    passphrase = getpass.getpass("[?] Digite sua Chave Mestra do DarkOS: ")
    
    salt = b"DARKOS_SSD_MASTER_SALT_2026"
    key = hashlib.pbkdf2_hmac('sha512', passphrase.encode(), salt, 50000)
    
    try:
        with open(container_path, "rb") as f:
            header = f.read(8)
            if header != b"DARKSSD1":
                print("[x] KERNEL PANIC: Assinatura do container inválida.")
                sys.exit(1)
            encrypted = f.read()
            
        decrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(encrypted))
        
        # Extrair temporariamente para a memória ou pasta segura de trabalho
        temp_zip = "temp_dark_extract.zip"
        with open(temp_zip, "wb") as f:
            f.write(decrypted)
            
        with zipfile.ZipFile(temp_zip, 'r') as zf:
            zf.extractall("dark_system_active")
            
        os.remove(temp_zip)
        print("[+] Autenticação bem-sucedida! DarkOS carregado com sucesso.")
        print("[+] Iniciando o DarkOS Shell...\n")
        
        # Entrar no diretório extraído e executar o shell
        os.chdir("dark_system_active")
        os.system(sys.executable + " dark_shell.py")
        
    except Exception as e:
        print(f"[x] Falha na descriptografia ou boot: {e}")
        print("[x] Senha incorreta ou container corrompido.")

if __name__ == "__main__":
    main()
