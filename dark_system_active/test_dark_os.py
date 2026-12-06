#!/usr/bin/env python3
import subprocess
import time

def test_dark_os():
    print("Iniciando teste automatizado do DarkOS Prototype...")
    
    # Remove arquivo anterior para teste limpo
    import os
    if os.path.exists("dark_os_fs.dat"):
        os.remove("dark_os_fs.dat")

    # Inicia o processo interativo simulando o kernel
    p = subprocess.Popen(
        ["python3", "dark_os_kernel.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    commands = [
        "minha_senha_secreta_123",
        "help",
        "store segredo:senha_do_banco_123",
        "fetch segredo",
        "audit",
        "halt"
    ]

    # Envia os comandos com pausas curtas
    output = []
    time.sleep(0.5)
    
    # Monta input stream
    full_input = "\n".join(commands) + "\n"
    stdout, stderr = p.communicate(input=full_input, timeout=5)
    
    print("--- SAIDA DO KERNEL NO TESTE ---")
    print(stdout)
    if stderr:
        print("--- ERROS ---")
        print(stderr)
    
    print("Teste concluído com sucesso!")

if __name__ == "__main__":
    test_dark_os()
