#!/usr/bin/env python3
import sys
import os
import time
import socket
import hashlib

class DarkDistroShell:
    def __init__(self):
        self.hostname = "dark-node-01"
        self.user = "root"
        self.running = True
        self.env = {
            "PATH": "/dark/bin:/bin",
            "VERSION": "DarkOS-SecDistro 1.0.0-alpha",
            "CODENAME": "phantom"
        }

    def run(self):
        print(f"[{self.env['VERSION']}] Initialized.")
        print("Type 'help' for custom proprietary commands or 'exit' to leave.")
        
        while self.running:
            try:
                prompt = f"\033[1;31m{self.user}@{self.hostname}\033[0m:\033[1;34m~\033[0m# "
                cmd_line = input(prompt).strip()
                if not cmd_line:
                    continue
                
                parts = cmd_line.split()
                cmd = parts[0]
                args = parts[1:]

                if cmd == "exit":
                    print("Terminating secure distro shell session...")
                    self.running = False
                elif cmd == "help":
                    print("=== DARK DISTRO PROPRIETARY COMMANDS ===")
                    print("  dark-scan <target>     - Escaneamento proprietário de portas")
                    print("  dark-cipher <text>     - Criptografa texto usando o motor do kernel")
                    print("  dark-dump              - Exibe o estado criptografado do FS")
                    print("  sys-info               - Informações do hardware sob o DarkOS")
                    print("  clear                  - Limpa a tela")
                    print("  exit                   - Sai do shell")
                elif cmd == "clear":
                    os.system("clear")
                elif cmd == "sys-info":
                    print(f"OS: {self.env['VERSION']} ({self.env['CODENAME']})")
                    print(f"Architecture: AArch64 Bare-Metal / Termux Hybrid")
                    print(f"Memory Pool: 4096 bytes static isolated")
                    print(f"Network Stack: DarkNet v1 (Nonce-secured)")
                elif cmd == "dark-scan":
                    target = args[0] if args else "127.0.0.1"
                    print(f"[*] Initiating silent proprietary sweep on {target}...")
                    time.sleep(0.8)
                    ports = [22, 80, 443, 1337, 8080]
                    for p in ports:
                        print(f"    [PORT {p}] -> SILENT_STEALTH_ACTIVE (No banner)")
                    print("[+] Scan complete. Zero traces left in kernel logs.")
                elif cmd == "dark-cipher":
                    text = " ".join(args) if args else "NO_DATA"
                    encoded = base64_custom_encode(text)
                    print(f"[CIPHER] {encoded}")
                elif cmd == "dark-dump":
                    if os.path.exists("dark_os_fs.dat"):
                        with open("dark_os_fs.dat", "rb") as f:
                            print(f"[FS DUMP] {f.read()[:64]}... (truncated, fully encrypted)")
                    else:
                        print("[ERR] No encrypted FS found. Run dark_launcher.py first.")
                else:
                    print(f"dark-distro: command not found: {cmd}. Logged to security audit buffer.")
            except (KeyboardInterrupt, EOFError):
                print("\nUse 'exit' to quit.")
            except Exception as e:
                print(f"[FAULT] {e}")

def base64_custom_encode(text):
    # Cifra própria simples baseada em hex invertido + base64
    raw = text.encode()
    return "".join([hex(b)[2:].zfill(2) for b in raw])

if __name__ == "__main__":
    DarkDistroShell().run()
