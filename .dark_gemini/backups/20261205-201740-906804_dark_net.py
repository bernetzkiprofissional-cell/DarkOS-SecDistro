import socket
import hashlib
import os

class DarkNetProtocol:
    """
    Protocolo de rede proprietário (Camada de enlace/transporte customizada).
    - Não utiliza TCP/IP convencional diretamente nas mensagens, encapsula
      os pacotes com cabeçalho proprietário e criptografia de chave simétrica por pacote.
    """
    def __init__(self, shared_secret: str, port: int = 9999):
        self.secret = shared_secret.encode()
        self.port = port
        self.magic_header = b"\xDA\x72\x05" # Magic bytes: D-A-R-K-O-S

    def _derive_packet_key(self, nonce: bytes) -> bytes:
        return hashlib.sha3_256(self.secret + nonce).digest()

    def pack_payload(self, payload: bytes) -> bytes:
        nonce = os.urandom(16)
        key = self._derive_packet_key(nonce)
        # Criptografia XOR com chave derivada por nonce
        encrypted = bytes([b ^ key[i % len(key)] for i, b in enumerate(payload)])
        # Formato do pacote: [Magic(3 bytes)][Nonce(16 bytes)][Tamanho(2 bytes)][Dados Cifrados]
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

if __name__ == "__main__":
    # Teste rápido do protocolo de rede
    net = DarkNetProtocol("minha_chave_de_rede")
    msg = b"OPCODE:PING_SECURE_NODE"
    
    packet = net.pack_payload(msg)
    print(f"Pacote gerado ({len(packet)} bytes): {packet[:10]}...")
    
    unpacked = net.unpack_payload(packet)
    print(f"Desempacotado com sucesso: {unpacked}")
