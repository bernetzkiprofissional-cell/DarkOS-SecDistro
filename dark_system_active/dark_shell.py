#!/usr/bin/env python3
"""
DarkOS Universal Shell & Linux Environment
Combina o motor de comandos customizados com a suíte Linux VFS completa.
"""

import os
import sys
import json
from dark_linux_core import LinuxEmulator

ALIASES_FILE = "dark_aliases.json"

class DarkShell:
    def __init__(self):
        self.aliases = self.load_aliases()
        self.linux = LinuxEmulator()
        self.running = True

    def load_aliases(self):
        if os.path.exists(ALIASES_FILE):
            try:
                with open(ALIASES_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "cls": "clear",
            "dserv": "python3 dark_net.py server",
            "dconn": "python3 dark_net.py client",
            "sysinfo": "uname -a"
        }

    def save_aliases(self):
        with open(ALIASES_FILE, "w") as f:
            json.dump(self.aliases, f, indent=4)

    def run(self):
        print("==================================================")
        print("  DarkOS Linux Custom Distro Shell [v2.0-ROOT]    ")
        print("==================================================ldr")
        print("Type 'help', 'exit', or standard Linux commands (ls, cat, ps, etc.)")
        
        while self.running:
            try:
                prompt = "\033[1;31mroot@dark-linux-master\033[0m:\033[1;34m" + self.linux.current_dir + "\033[0m# "
                cmd_line = input(prompt).strip()
                if not cmd_line:
                    continue
                
                if cmd_line == "exit":
                    print("Exiting DarkOS Linux Shell...")
                    break
                elif cmd_line == "help":
                    print("DarkOS Linux Shell Commands:")
                    print("  help              - Mostra esta ajuda")
                    print("  exit              - Sai do shell")
                    print("  alias-set <k> <v> - Define um novo alias")
                    print("  aliases           - Lista todos os aliases")
                    print("  [Linux Cmds]      - ls, cat, uname, ps, ifconfig, df, free, whoami, pwd, etc.")
                    continue
                elif cmd_line.startswith("alias-set "):
                    parts = cmd_line.split(" ", 2)
                    if len(parts) == 3:
                        self.aliases[parts[1]] = parts[2]
                        self.save_aliases()
                        print(f"[+] Alias '{parts[1]}' configurado com sucesso.")
                    else:
                        print("Usage: alias-set <custom> <real_command>")
                    continue
                elif cmd_line == "aliases":
                    for k, v in self.aliases.items():
                        print(f"  {k} -> {v}")
                    continue

                # Expandir aliases
                if cmd_line in self.aliases:
                    cmd_line = self.aliases[cmd_line]

                # Executar no kernel Linux VFS
                self.linux.execute(cmd_line)

            except (KeyboardInterrupt, EOFError):
                print("\n[+] Use 'exit' para sair do shell.")
            except Exception as e:
                print(f"[!] Erro no shell: {e}")

if __name__ == "__main__":
    shell = DarkShell()
    shell.run()
