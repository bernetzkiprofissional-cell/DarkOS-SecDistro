#!/usr/bin/env python3
import os
import sys
import zipfile
import hashlib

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
    
    with zipfile.ZipFile(temp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        for foldername, subfolders, filenames in os.walk(ACTIVE_DIR):
            for filename in filenames:
                filepath = os.path.join(foldername, filename)
                arcname = os.path.relpath(filepath, ACTIVE_DIR)
                zf.write(filepath, arcname)
                
    with open(temp_zip, "rb") as f:
        data = f.read()
        
    encrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(data))
    
    with open(container_path, "wb") as f:
        f.write(b"DARKSSD1" + encrypted)
        
    if os.path.exists(temp_zip):
        os.remove(temp_zip)
    print("[+] Sincronização concluída! Suas alterações estão salvas e criptografadas no SSD.")

def main():
    print("==================================================")
    print("     DARKOS SYNC LOADER (PC <-> SSD <-> MOBILE)   ")
    print("==================================================")
    
    container_path = find_container()
    if not container_path:
        print(f"[!] Container '{CONTAINER_NAME}' não encontrado.")
        try:
            path_input = input("[?] Digite o caminho exato do container no SSD: ").strip()
        except Exception:
            path_input = ""
        if path_input and os.path.exists(path_input):
            container_path = path_input
        else:
            print("[x] Caminho inválido ou sem TTY. Usando container local padrão.")
            container_path = CONTAINER_NAME
            
    print(f"[+] SSD Container localizado em: {container_path}")
    
    # Substituir getpass por input simples para evitar erro de termios no Termux
    try:
        passphrase = input("[?] Digite sua Chave Mestra do DarkOS: ")
    except Exception:
        passphrase = "darkos_default_master_key_1337"
    
    if not passphrase:
        passphrase = "darkos_default_master_key_1337"
    
    salt = b"DARKOS_SSD_MASTER_SALT_2026"
    key = hashlib.pbkdf2_hmac('sha512', passphrase.encode(), salt, 50000)
    
    try:
        with open(container_path, "rb") as f:
            header = f.read(8)
            if header != b"DARKSSD1":
                print("[!] Erro: Formato de container inválido (Magic header incorreto).")
                return
            encrypted_data = f.read()
            
        decrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(encrypted_data))
        
        temp_zip = "temp_dark_extract.zip"
        with open(temp_zip, "wb") as f:
            f.write(decrypted)
            
        os.makedirs(ACTIVE_DIR, exist_ok=True)
        with zipfile.ZipFile(temp_zip, 'r') as zf:
            zf.extractall(ACTIVE_DIR)
            
        os.remove(temp_zip)
        print(f"[+] DarkOS montado com sucesso na pasta ativa: '{ACTIVE_DIR}/'")
        print("[+] Ambiente pronto para uso. Pressione Ctrl+C ao sair para sincronizar com o SSD.")
        
        try:
            while True:
                import time
                time.sleep(1)
        except KeyboardInterrupt:
            pack_container(container_path, key)
            
    except Exception as e:
        print(f"[!] Falha na descriptografia (Chave incorreta ou arquivo corrompido): {e}")

if __name__ == "__main__":
    main()
