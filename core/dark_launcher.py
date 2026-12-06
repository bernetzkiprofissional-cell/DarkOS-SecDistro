#!/usr/bin/env python3
import sys
import os

# Wrapper para garantir compatibilidade total de TTY no Termux/Android
sys.path.append(os.path.join(os.path.dirname(__file__), "../kernel"))
from dark_os_kernel import DarkOSKernel

def main():
    print("========================================")
    print("   DARK_OS SECURE LAUNCHER v0.1         ")
    print("========================================")
    
    # Input seguro sem falhar em subshells do termux
    try:
        import getpass
        passphrase = getpass.getpass("ENTER ROOT PASSPHRASE: ")
    except Exception:
        passphrase = input("ENTER ROOT PASSPHRASE (fallback): ")

    if not passphrase:
        print("[ERR] Passphrase cannot be empty.")
        sys.exit(1)

    kernel = DarkOSKernel()
    kernel.master_key = kernel._derive_key(passphrase)

    if os.path.exists(kernel.fs_store):
        try:
            with open(kernel.fs_store, "rb") as f:
                raw = f.read()
            dec = kernel._decrypt(raw)
            if not dec.startswith(b"DARKFS_MAGIC"):
                print("KERNEL PANIC: Invalid key or corrupted storage.")
                sys.exit(1)
        except Exception:
            print("KERNEL PANIC: Decryption failed.")
            sys.exit(1)
    else:
        init_data = b"DARKFS_MAGIC:SECURE_ROOT_INITIALIZED"
        with open(kernel.fs_store, "wb") as f:
            f.write(kernel._encrypt(init_data))

    kernel.session_active = True
    print("KERNEL LOADED. SECURE PROTOCOL ACTIVE.")
    kernel.shell_loop()

if __name__ == "__main__":
    main()
