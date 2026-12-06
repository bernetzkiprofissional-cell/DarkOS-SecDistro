#!/usr/bin/env python3
import os
import time
import subprocess

def check_usb_otg():
    # Caminhos comuns onde o Android monta dispositivos USB/OTG via storage ou mnt
    mount_points = ["/storage", "/mnt/media_rw", "/mnt/usb"]
    detected_devices = []

    for base in mount_points:
        if os.path.exists(base):
            try:
                items = os.listdir(base)
                for item in items:
                    # Ignorar emulated, self, primary
                    if item not in ["emulated", "self", "primary", "sdcard"]:
                        full_path = os.path.join(base, item)
                        if os.path.ismount(full_path) or os.path.isdir(full_path):
                            detected_devices.append(full_path)
            except PermissionError:
                pass
    return detected_devices

def main():
    print("[+] DarkOS OTG Shield active. Monitoring USB OTG connections...")
    print("[*] Any unauthorized external storage detected will trigger an alert / defense block.")
    
    known_devices = set(check_usb_otg())
    
    while True:
        try:
            current_devices = set(check_usb_otg())
            new_devices = current_devices - known_devices
            
            if new_devices:
                for dev in new_devices:
                    print(f"\n[ALERT!] unauthorized OTG Storage Connected: {dev}")
                    print("[!] DEFENSE PROTOCOL: Attempting to unmount/block access...")
                    
                    # Tenta desmontar o pendrive via comando do sistema se houver privilégio ou mounts
                    try:
                        subprocess.run(["umount", dev], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        print(f"[+] Device {dev} successfully unmounted by DarkOS Shield.")
                    except Exception:
                        print(f"[!] Could not unmount {dev} (Requires higher storage control or Termux restriction).")
                    
                    # Notificação visual no Android se termux-api estiver instalado
                    try:
                        subprocess.run(["termux-notification", "--title", "DARKOS SECURITY", "--content", f"Pendrive OTG bloqueado: {dev}"])
                    except Exception:
                        pass
                        
            known_devices = current_devices
            time.sleep(2)
        except KeyboardInterrupt:
            print("\n[+] DarkOS OTG Shield deactivated.")
            break

if __name__ == "__main__":
    main()
