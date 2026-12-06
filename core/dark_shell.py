#!/usr/bin/env python3
import sys
import os
import time
import json

ALIASES_FILE = os.path.join(os.path.dirname(__file__), "dark_aliases.json")

class DarkDistroShell:
    def __init__(self, ssd_mode=False):
        self.hostname = "dark-node-01"
        self.user = "root"
        self.running = True
        self.ssd_mode = ssd_mode
        self.load_aliases()
        self.env = {
            "VERSION": "DarkOS-SecDistro 1.1.0-phantom",
        }

    def load_aliases(self):
        if os.path.exists(ALIASES_FILE):
            try:
                with open(ALIASES_FILE, "r") as f:
                    self.aliases = json.load(f)
            except Exception:
                self.aliases = {}
        else:
            self.aliases = {}

    def save_aliases(self):
        with open(ALIASES_FILE, "w") as f:
            json.dump(self.aliases, f, indent=2)

    def run(self):
        mode_str = "SSD Active" if self.ssd_mode else "Internal"
        print(f"[{self.env['VERSION']}] Custom Command Engine Active ({mode_str}).")
        print("Type 'help' for commands, 'alias-set <custom> <real>' to map new commands.")
        
        while self.running:
            try:
                # Se estiver no modo SSD, cor azul (1;34m), senão vermelho (1;31m)
                color_code = "1;34m" if self.ssd_mode else "1;31m"
                prompt = f"\033[{color_code}{self.user}@{self.hostname}\033[0m:\033[1;34m~\033[0m# "
                cmd_line = input(prompt).strip()
                if not cmd_line:
                    continue
                
                parts = cmd_line.split()
                cmd = parts[0]
                args = parts[1:]

                # Verificar se o comando é um alias customizado
                if cmd in self.aliases:
                    mapped_cmd = self.aliases[cmd]
                    if args:
                        mapped_cmd += " " + " ".join(args)
                    print(f"[*] Executing mapped protocol: {cmd} -> {mapped_cmd}")
                    os.system(mapped_cmd)
                    continue

                if cmd == "exit":
                    print("Terminating secure shell session...")
                    self.running = False
                elif cmd == "help":
                    print("=== DARK DISTRO COMMAND MAPPING ===")
                    print("  alias-set <custom> <command> - Cria um novo comando customizado")
                    print("  alias-list                   - Lista todos os mapeamentos atuais")
                    print("  alias-del <custom>           - Remove um comando customizado")
                    print("  otg-lock <arquivo>           - Cifra arquivo do pendrive OTG com chave do DarkOS")
                    print("  otg-unlock <arquivo.darklock>- Descifra arquivo do pendrive OTG")
                    print("  sys-info                     - Informações do sistema")
                    print("  clear                        - Limpa a tela")
                    print("  exit                         - Sai do shell")
                    print("  ls / dir                     - Lista arquivos do diretório atual")
                    print("  cd <pasta>                   - Navega entre diretórios")
                    print("  cat <arquivo>                - Exibe o conteúdo de um arquivo")
                    print("\n--- Mapeamentos Atuais ---")
                    for k, v in self.aliases.items():
                        print(f"  {k} ==> {v}")
                elif cmd == "clear":
                    os.system("clear")
                elif cmd == "cls":
                    os.system("clear")
                elif cmd in ["ls", "dir", "cd", "cat", "pwd", "mkdir", "rm"]:
                    # Comandos essenciais de navegação e arquivos redirecionados diretamente para o SO hospedeiro
                    try:
                        if cmd == "cd":
                            if args:
                                os.chdir(args[0])
                            else:
                                os.chdir(os.path.expanduser("~"))
                        else:
                            os.system(cmd_line)
                    except Exception as ex:
                        print(f"[Error] {ex}")
                elif cmd == "sys-info":
                    print(f"OS: {self.env['VERSION']}")
                    print(f"Custom Aliases Loaded: {len(self.aliases)}")
                elif cmd == "otg-lock":
                    if not args:
                        print("Usage: otg-lock <caminho_do_arquivo_no_otg>")
                    else:
                        target = args[0]
                        if os.path.exists(target):
                            import hashlib
                            passphrase = input("Digite a chave mestra OTG do DarkOS: ")
                            key = hashlib.pbkdf2_hmac('sha512', passphrase.encode(), b"DARK_OTG_SALT", 10000)
                            with open(target, "rb") as f:
                                data = f.read()
                            encrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(data))
                            locked_path = target + ".darklock"
                            with open(locked_path, "wb") as f:
                                f.write(b"DARKOTG1" + encrypted)
                            os.remove(target)
                            print(f"[+] Arquivo blindado com sucesso: {locked_path}")
                        else:
                            print(f"[!] Arquivo não encontrado: {target}")
                elif cmd == "otg-unlock":
                    if not args:
                        print("Usage: otg-unlock <caminho_do_arquivo.darklock>")
                    else:
                        target = args[0]
                        if os.path.exists(target) and target.endswith(".darklock"):
                            import hashlib
                            passphrase = input("Digite a chave mestra OTG do DarkOS: ")
                            key = hashlib.pbkdf2_hmac('sha512', passphrase.encode(), b"DARK_OTG_SALT", 10000)
                            with open(target, "rb") as f:
                                header = f.read(8)
                                if header != b"DARKOTG1":
                                    print("[!] KERNEL PANIC: Arquivo corrompido ou chave incorreta.")
                                    return
                                encrypted = f.read()
                            decrypted = bytearray(b ^ key[i % len(key)] for i, b in enumerate(encrypted))
                            orig_path = target[:-9]
                            with open(orig_path, "wb") as f:
                                f.write(decrypted)
                            os.remove(target)
                            print(f"[+] Arquivo descifrado com sucesso: {orig_path}")
                        else:
                            print(f"[!] Arquivo .darklock não encontrado: {target}")
                elif cmd == "alias-set":
                    if len(args) < 2:
                        print("Usage: alias-set <seu_comando> <comando_real>")
                    else:
                        alias_name = args[0]
                        real_cmd = " ".join(args[1:])
                        self.aliases[alias_name] = real_cmd
                        self.save_aliases()
                        print(f"[+] Command mapped successfully: '{alias_name}' -> '{real_cmd}'")
                elif cmd == "alias-list":
                    print("=== CUSTOM COMMAND MAPS ===")
                    for k, v in self.aliases.items():
                        print(f"  {k} : {v}")
                elif cmd == "alias-del":
                    if not args:
                        print("Usage: alias-del <seu_comando>")
                    else:
                        target = args[0]
                        if target in self.aliases:
                            del self.aliases[target]
                            self.save_aliases()
                            print(f"[-] Removed alias: {target}")
                        else:
                            print(f"[!] Alias not found: {target}")
                else:
                    print(f"dark-distro: command not found: {cmd}. Type 'help' or create alias with 'alias-set'.")
            except (KeyboardInterrupt, EOFError):
                print("\nUse 'exit' to quit.")
            except Exception as e:
                print(f"[FAULT] {e}")

if __name__ == "__main__":
    import sys
    ssd_flag = "--ssd" in sys.argv or os.path.exists("/storage/emulated/0/storage") or "ssd" in "".join(sys.argv).lower()
    DarkDistroShell(ssd_mode=ssd_flag).run()
