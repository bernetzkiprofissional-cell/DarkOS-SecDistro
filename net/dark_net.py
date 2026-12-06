import socket
import hashlib
import os
import threading

class DarkNetProtocol:
    """
    Protocolo de rede proprietário (Camada de enlace/transporte customizada).
    Encapsula pacotes com cabeçalho proprietário e criptografia baseada em SHA3.
    """
    def __init__(self, shared_secret: str, port: int = 9999):
        self.secret = shared_secret.encode()
        self.port = port
        self.magic_header = b"\xDA\x72\x05" # Magic bytes: DARKOS

    def _derive_packet_key(self, nonce: bytes) -> bytes:
        return hashlib.sha3_256(self.secret + nonce).digest()

    def pack_payload(self, payload: bytes) -> bytes:
        nonce = os.urandom(16)
        key = self._derive_packet_key(nonce)
        encrypted = bytes([b ^ key[i % len(key)] for i, b in enumerate(payload)])
        length = len(encrypted).to_bytes(2, 'big')
        return self.magic_header + nonce + length + encrypted

    def unpack_payload(self, raw_packet: bytes) -> bytes:
        if not raw_packet.startswith(self.magic_header):
            raise ValueError("Invalid packet magic header (Protocol Violation)")
        
        nonce = raw_packet[3:19]
        length = int.from_bytes(raw_packet[19:21], 'big')
        encrypted = raw_packet[21:21+length]
        
        key = self._derive_packet_key(nonce)
        decrypted = bytes([b ^ key[i % len(key)] for i, b in enumerate(encrypted)])
        return decrypted


class DarkServer:
    """
    Servidor de Rede Criptografada do DarkOS.
    Aguarda conexões TCP e processa comandos encapsulados pelo DarkNetProtocol.
    """
    def __init__(self, host: str, port: int, shared_secret: str, shell_callback=None):
        self.host = host
        self.port = port
        self.proto = DarkNetProtocol(shared_secret, port)
        self.shell_callback = shell_callback
        self.server_socket = None
        self.is_running = False

    def start(self):
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(5)
            self.is_running = True
            print(f"[+] DarkOS Encrypted Server active on {self.host}:{self.port}")
            
            while self.is_running:
                try:
                    client_sock, addr = self.server_socket.accept()
                    threading.Thread(target=self._handle_client, args=(client_sock, addr), daemon=True).start()
                except socket.error:
                    break
        except Exception as e:
            print(f"[!] Server error: {e}")
        finally:
            if self.server_socket:
                self.server_socket.close()

    def stop(self):
        self.is_running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
        print("[-] DarkOS Server stopped.")

    def _handle_client(self, client_sock, addr):
        print(f"[+] Secure node connected: {addr[0]}:{addr[1]}")
        try:
            while self.is_running:
                header = client_sock.recv(21)
                if not header:
                    break
                if not header.startswith(self.proto.magic_header):
                    client_sock.sendall(b"ERROR:PROTOCOL_VIOLATION")
                    break
                
                length = int.from_bytes(header[19:21], 'big')
                payload_data = client_sock.recv(length)
                raw_packet = header + payload_data
                
                try:
                    decrypted_cmd = self.proto.unpack_payload(raw_packet).decode('utf-8', errors='ignore')
                    print(f"[*] Executing remote command from {addr[0]}: {decrypted_cmd}")
                    
                    if self.shell_callback:
                        result = self.shell_callback(decrypted_cmd)
                    else:
                        result = f"ACK: Executed {decrypted_cmd}"
                    
                    response_packet = self.proto.pack_payload(result.encode('utf-8'))
                    client_sock.sendall(response_packet)
                except Exception as ex:
                    err_packet = self.proto.pack_payload(f"ERROR:{str(ex)}".encode())
                    client_sock.sendall(err_packet)
        except Exception:
            pass
        finally:
            client_sock.close()
            print(f"[-] Node disconnected: {addr[0]}")


class DarkClient:
    """
    Cliente de Rede Criptografada do DarkOS.
    Conecta-se ao DarkServer usando pacotes blindados.
    """
    def __init__(self, host: str, port: int, shared_secret: str):
        self.host = host
        self.port = port
        self.proto = DarkNetProtocol(shared_secret, port)

    def send_command(self, cmd: str) -> str:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(10)
        try:
            s.connect((self.host, self.port))
            packet = self.proto.pack_payload(cmd.encode('utf-8'))
            s.sendall(packet)
            
            header = s.recv(21)
            if not header:
                return "ERROR: No response"
            length = int.from_bytes(header[19:21], 'big')
            payload = s.recv(length)
            full_resp = header + payload
            return self.proto.unpack_payload(full_resp).decode('utf-8', errors='ignore')
        except Exception as e:
            return f"ERROR: Connection failed -> {e}"
        finally:
            s.close()


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage:")
        print("  Server: python3 net/dark_net.py server <port> <secret>")
        print("  Client: python3 net/dark_net.py client <host> <port> <secret> <command>")
        sys.exit(1)
    
    mode = sys.argv[1]
    if mode == "server":
        port = int(sys.argv[2])
        secret = sys.argv[3] if len(sys.argv) > 3 else "darksecret"
        srv = DarkServer("0.0.0.0", port, secret, shell_callback=lambda c: os.popen(c).read())
        try:
            srv.start()
            while True:
                import time
                time.sleep(1)
        except KeyboardInterrupt:
            srv.stop()
    elif mode == "client":
        host = sys.argv[2]
        port = int(sys.argv[3])
        secret = sys.argv[4]
        cmd = " ".join(sys.argv[5:]) if len(sys.argv) > 5 else "sys-info"
        cli = DarkClient(host, port, secret)
        print(f"[*] Sending encrypted command to {host}:{port}...")
        resp = cli.send_command(cmd)
        print(f"[+] Response:\n{resp}")
