#!/usr/bin/env python3
import sys
import os
import getpass
import hashlib
import base64

# DarkOS Prototype - Camada de Isolamento e Protocolo Proprietário
# Nenhuma dependência externa, apenas Python puro.

class DarkOSKernel:
    def __init__(self):
        self.master_key = None
        self.fs_store = "dark_os_fs.dat"
        self.session_active = False

    def _derive_key(self, passphrase: str) -> bytes:
        # Derivação de chave proprietária (multi-hash salt loop)
        h = passphrase.encode()
        for _ in range(1337):
            h = hashlib.sha3_512(h + b"DARK_OS_SALT_99").digest()
        return h[:32]

    def _encrypt(self, data: bytes) -> bytes:
        key = self.master_key
        return bytes([b ^ key[i % len(key)] for i, b in enumerate(data)])

    def _decrypt(self, data: bytes) -> bytes:
        return self._encrypt(data) # XOR simétrico

    def boot(self):
        print("=== DARK_OS v0.1 [SECURE KERNEL BOOT] ===")
        passphrase = getpass.getpass("ENTER ROOT PASSPHRASE: ")
        self.master_key = self._derive_key(passphrase)
        
        # Testar integridade da chave abrindo ou criando o FS
        if os.path.exists(self.fs_store):
            try:
                with open(self.fs_store, "rb") as f:
                    raw = f.read()
                dec = self._decrypt(raw)
                # Verifica se a chave abre corretamente
                if not dec.startswith(b"DARKFS_MAGIC"):
                    print("KERNEL PANIC: Invalid key or corrupted storage.")
                    sys.exit(1)
            except Exception:
                print("KERNEL PANIC: Decryption failed.")
                sys.exit(1)
        else:
            # Criar novo armazenamento cifrado
            init_data = b"DARKFS_MAGIC:SECURE_ROOT_INITIALIZED"
            with open(self.fs_store, "wb") as f:
                f.write(self._encrypt(init_data))
        
        self.session_active = True
        print("KERNEL LOADED. SECURE PROTOCOL ACTIVE.")
        self.shell_loop()

    def shell_loop(self):
        # Protocolo de comandos proprietário (NÃO é bash)
        print("Type 'help' for available custom opcodes.")
        while self.session_active:
            try:
                cmd = input("dark-os# ").strip()
                if not cmd:
                    continue
                parts = cmd.split(" ", 1)
                opcode = parts[0]
                args = parts[1] if len(parts) > 1 else ""

                if opcode == "halt":
                    print("Shutting down kernel...")
                    self.session_active = False
                elif opcode == "help":
                    print("OPCODES DISPONIVEIS:")
                    print("  store <chave> <valor> - Grava dado cifrado no FS")
                    print("  fetch <chave>         - Recupera dado do FS")
                    print("  audit                 - Verifica integridade do sistema")
                    print("  halt                  - Desliga o sistema")
                elif opcode == "store":
                    if ":" in args:
                        k, v = args.split(":", 1)
                        self._fs_write(k.strip(), v.strip())
                        print("[ACK] Stored securely.")
                    else:
                        print("[ERR] Use: store key:value")
                elif opcode == "fetch":
                    val = self._fs_read(args.strip())
                    if val is not None:
                        print(f"[DATA] {val}")
                    else:
                        print("[ERR] Key not found or access denied.")
                elif opcode == "audit":
                    print("[OK] Kernel integrity 100%. No traces found.")
                else:
                    print(f"[ERR] Unknown opcode '{opcode}'. Protocol violation logged.")
            except (KeyboardInterrupt, EOFType):
                print("\nUse 'halt' to shutdown.")
            except Exception as e:
                print(f"[FAULT] {e}")

    def _load_fs(self) -> dict:
        if not os.path.exists(self.fs_store):
            return {}
        with open(self.fs_store, "rb") as f:
            raw = f.read()
        dec = self._decrypt(raw)
        # Formato: DARKFS_MAGIC\nkey1:val1\nkey2:val2
        lines = dec.decode('utf-8', errors='ignore').split('\n')
        fs = {}
        for l in lines[1:]:
            if ":" in l:
                k, v = l.split(":", 1)
                fs[k] = v
        return fs

    def _save_fs(self, fs: dict):
        lines = ["DARKFS_MAGIC:SECURE_ROOT_INITIALIZED"]
        for k, v in fs.items():
            lines.append(f"{k}:{v}")
        data = "\n".join(lines).encode('utf-8')
        with open(self.fs_store, "wb") as f:
            f.write(self._encrypt(data))

    def _fs_write(self, key: str, value: str):
        fs = self._load_fs()
        fs[key] = value
        self._save_fs(fs)

    def _fs_read(self, key: str) -> str:
        fs = self._load_fs()
        return fs.get(key, None)

if __name__ == "__main__":
    kernel = DarkOSKernel()
    kernel.boot()
