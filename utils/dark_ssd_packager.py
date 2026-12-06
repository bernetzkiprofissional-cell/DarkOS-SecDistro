#!/usr/bin/env python3
import os
import zipfile
import hashlib
import datetime

DOC_ARCHIVE = "DarkOS_Complete_Documentation_and_Source.zip"
SECURE_CONTAINER = "DarkOS_SSD_Master_Container.dark"

def build_package():
    print("[*] Compilando documentação completa e código-fonte do DarkOS...")
    
    files_to_pack = [
        "kernel/dark_os_kernel.py",
        "kernel/dark_os_kernel.c",
        "kernel/test_dark_os.py",
        "net/dark_net.py",
        "core/dark_shell.py",
        "core/dark_aliases.json",
        "utils/dark_otg_shield.py",
        "kernel/Makefile"
    ]
    
    with zipfile.ZipFile(DOC_ARCHIVE, 'w') as zf:
        for f in files_to_pack:
            if os.path.exists(f):
                arcname = os.path.basename(f)
                zf.write(f, arcname)
                print(f"    [+] Adicionado ao pacote: {f}")
            else:
                print(f"    [!] Arquivo não encontrado (ignorado): {f}")
        
        manifest = f"""DARKOS / DARKDISTRO - SECURE SYSTEM DOCUMENTATION
Generated: {datetime.datetime.now()}
Architecture: AArch64 / Termux Hybrid Bare-Metal & Python Core
Security: SHA3-512 Master Key Derivation, Custom OTG Shield, Dynamic Aliases

COMPONENTS:
1. dark_os_kernel.py: Kernel principal com FS cifrado (dark_os_fs.dat).
2. dark_os_kernel.c: Protótipo C bare-metal sem stdlib com _start próprio.
3. dark_net.py: Camada de protocolo de rede proprietário com nonces.
4. dark_shell.py: Shell interativo customizado com motor de remapeamento.
5. dark_aliases.json: Arquivo de comandos camuflados do usuário.
6. dark_otg_shield.py: Monitor e blindagem de dispositivos OTG / pendrives.
"""
        zf.writestr("DARKOS_MANIFEST.txt", manifest)
        print("    [+] Manifesto de documentação interna gerado.")

    passphrase = "darkos_default_master_key_1337"
    print(f"[*] Gerando container mestre com chave padrão de automação...")
    salt = b"DARKOS_SSD_MASTER_SALT_2026"
    key = hashlib.pbkdf2_hmac('sha512', passphrase.encode(), salt, 50000)

    with open(DOC_ARCHIVE, "rb") as f:
        data = f.read()

    encrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(data))

    with open(SECURE_CONTAINER, "wb") as f:
        f.write(b"DARKSSD1" + encrypted)

    os.remove(DOC_ARCHIVE)
    print(f"\n[+] Sucesso! Container mestre para o SSD criado: {SECURE_CONTAINER}")

if __name__ == "__main__":
    build_package()
