#!/data/data/com.termux/files/usr/bin/bash
echo "=== Iniciando DarkOS Web + Túnel SSH ==="
pkill -f dark_remote_web.py
pkill -f "ssh.*localhost.run"

echo "[1/2] Iniciando servidor web Flask (DarkOS PTY)..."
cd ~/downloads
nohup python3 dark_remote_web.py > ~/dark_web.log 2>&1 &
sleep 2

echo "[2/2] Abrindo túnel público (localhost.run)..."
nohup ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -R 80:localhost:5000 nokey@localhost.run > ~/ssh_tunnel.log 2>&1 &
sleep 3

echo ""
echo "=== TUDO PRONTO! ==="
echo "Link público atual:"
grep -oE "https://[a-zA-Z0-9.-]+\.app\.lhr\.life" ~/ssh_tunnel.log | tail -n 1
echo ""
echo "Para o túnel continuar rodando e não fechar ao sair da sessão, mantenha esta janela aberta"
echo "ou execute em segundo plano com 'termux-wake-lock'."
