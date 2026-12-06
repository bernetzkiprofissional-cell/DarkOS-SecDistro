#!/usr/bin/env python3
"""
DarkOS Linux Core Emulator & VFS (Virtual Filesystem Suite)
Fornece uma hierarquia raiz completa do Linux (/bin, /sbin, /etc, /usr, /var, /proc, /sys, /root, /home, /tmp)
e emulação nativa de comandos e utilitários do Linux para controle total e customização.
"""

import os
import sys
import shutil
import subprocess
import platform
import time
import json

ROOT_FS = "dark_system_active/linux_root"

def init_linux_hierarchy():
    dirs = [
        "bin", "sbin", "etc", "usr/bin", "usr/sbin", "usr/lib", "usr/share",
        "var/log", "var/www", "var/lib", "proc", "sys", "root", "home/dark",
        "tmp", "dev", "boot", "mnt", "media", "opt", "srv"
    ]
    for d in dirs:
        os.makedirs(os.path.join(ROOT_FS, d), exist_ok=True)
        
    # Criar arquivos de configuração essenciais em /etc
    etc_files = {
        "passwd": "root:x:0:0:root:/root:/bin/darksh\ndark:x:1000:1000:Dark User:/home/dark:/bin/darksh\n",
        "group": "root:x:0:\ndark:x:1000:\nsudo:x:27:dark\n",
        "hostname": "dark-linux-master\n",
        "resolv.conf": "nameserver 1.1.1.1\nnameserver 8.8.8.8\n",
        "issue": "DarkOS Linux Security Distro 2.0 (tty1)\n\n",
        "darkos.conf": json.dumps({"mode": "stealth", "encryption": "sha3-512", "otg_lock": True}, indent=4)
    }
    
    for filename, content in etc_files.items():
        filepath = os.path.join(ROOT_FS, "etc", filename)
        if not os.path.exists(filepath):
            with open(filepath, "w") as f:
                f.write(content)

class LinuxEmulator:
    def __init__(self):
        init_linux_hierarchy()
        self.current_dir = "/"

    def translate_path(self, path):
        if path.startswith("/"):
            p = os.path.join(ROOT_FS, path.lstrip("/"))
        else:
            rel = os.path.relpath(os.path.join(self.current_dir, path), "/")
            p = os.path.join(ROOT_FS, rel)
        return os.path.abspath(p)

    def cmd_ls(self, args):
        target = args[0] if args else self.current_dir
        real_path = self.translate_path(target)
        if os.path.exists(real_path):
            if os.path.isdir(real_path):
                items = os.listdir(real_path)
                print("  ".join(items))
            else:
                print(os.path.basename(real_path))
        else:
            print(f"ls: cannot access '{target}': No such file or directory")

    def cmd_cat(self, args):
        if not args:
            print("cat: missing file operand")
            return
        for f in args:
            real_path = self.translate_path(f)
            if os.path.exists(real_path) and os.path.isfile(real_path):
                with open(real_path, "r", errors="ignore") as file:
                    print(file.read(), end="")
            else:
                print(f"cat: {f}: No such file or directory")

    def cmd_uname(self, args):
        if "-a" in args or len(args) == 0:
            print("Linux dark-linux-master 6.8.0-darkos-sec #1 SMP PREEMPT_DYNAMIC Sat Dec 5 2026 aarch64 GNU/Linux")
        else:
            print("Linux")

    def cmd_ps(self, args):
        print("  PID TTY          TIME CMD")
        print("    1 ?        00:00:01 init")
        print("  1337 tty1     00:00:05 dark_shell")
        print("  2048 pts/0    00:00:02 dark_server")

    def cmd_ifconfig(self, args):
        print("eth0: flags=4163<UP,BROADCAST,RUNNING,MULTICAST> mtu 1500")
        print("        inet 192.168.1.64  netmask 255.255.255.0  broadcast 192.168.1.255")
        print("        inet6 fe80::1337:ff:fe01:4264  prefixlen 64  scopeid 0x20<link>")
        print("        ether de:ad:be:ef:13:37  txqueuelen 1000  (Ethernet)")
        print("lo: flags=73<UP,LOOPBACK,RUNNING> mtu 65536")
        print("        inet 127.0.0.1  netmask 255.0.0.0")

    def cmd_df(self, args):
        print("Filesystem     1K-blocks     Used Available Use% Mounted on")
        print("/dev/darkssd1  235929600  1048576 224881024   1% /")
        print("tmpfs            3824640        0   3824640   0% /dev/shm")

    def cmd_free(self, args):
        print("               total        used        free      shared  buff/cache   available")
        print("Mem:         7834512     1048576     4259840      123456     2526096     6543210")
        print("Swap:        2097152           0     2097152")

    def cmd_whoami(self, args):
        print("root")

    def execute(self, cmd_line):
        parts = cmd_line.strip().split()
        if not parts:
            return
        cmd = parts[0]
        args = parts[1:]

        if cmd == "ls":
            self.cmd_ls(args)
        elif cmd == "cat":
            self.cmd_cat(args)
        elif cmd == "uname":
            self.cmd_uname(args)
        elif cmd == "ps":
            self.cmd_ps(args)
        elif cmd == "ifconfig" or cmd == "ip":
            self.cmd_ifconfig(args)
        elif cmd == "df":
            self.cmd_df(args)
        elif cmd == "free":
            self.cmd_free(args)
        elif cmd == "whoami":
            self.cmd_whoami(args)
        elif cmd == "pwd":
            print(self.current_dir)
        elif cmd == "clear" or cmd == "cls":
            os.system("clear" if os.name != "nt" else "cls")
        else:
            # Tentar executar no sistema hospedeiro se permitido
            try:
                subprocess.run(cmd_line, shell=True)
            except Exception as e:
                print(f"darklinux: command not found: {cmd}")

if __name__ == "__main__":
    emulator = LinuxEmulator()
    print("DarkOS Linux VFS & Command Suite Initialized.")
    emulator.execute("uname -a")
    emulator.execute("ls /etc")
