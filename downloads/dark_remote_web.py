from flask import Flask, render_template_string, request
import pty
import os
import select
import subprocess
import threading
import time

app = Flask(__name__)

# Mantém uma sessão de terminal ativa (pseudoterminal pty)
master_fd, slave_fd = pty.openpty()
shell_process = subprocess.Popen(
    ["bash"],
    stdin=slave_fd,
    stdout=slave_fd,
    stderr=slave_fd,
    preexec_fn=os.setsid,
    universal_newlines=False
)

output_buffer = b""
buffer_lock = threading.Lock()

def read_output():
    global output_buffer
    while True:
        try:
            r, _, _ = select.select([master_fd], [], [], 0.1)
            if master_fd in r:
                data = os.read(master_fd, 1024)
                if data:
                    with buffer_lock:
                        output_buffer += data
        except Exception:
            break

t = threading.Thread(target=read_output, daemon=True)
t.start()

HTML_PAGE = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DarkOS Interactive Terminal</title>
    <style>
        body { background: #080c14; color: #38bdf8; font-family: monospace; padding: 15px; max-width: 900px; margin: auto; }
        h1 { color: #f43f5e; text-align: center; font-size: 22px; }
        pre { background: #020617; color: #4ade80; padding: 15px; border-radius: 6px; border: 1px solid #1e293b; height: 400px; overflow-y: scroll; white-space: pre-wrap; word-wrap: break-word; font-size: 14px; }
        .input-group { display: flex; margin-top: 10px; gap: 10px; }
        input[type="text"] { flex: 1; background: #1e293b; color: #f8fafc; border: 1px solid #334155; padding: 12px; font-size: 16px; border-radius: 4px; }
        button { background: #e11d48; color: white; border: none; padding: 12px 24px; font-size: 16px; cursor: pointer; border-radius: 4px; font-weight: bold; }
        button:hover { background: #be123c; }
        .hints { margin-top: 10px; font-size: 13px; color: #94a3b8; text-align: center; }
    </style>
</head>
<body>
    <h1>DarkOS Terminal Compartilhado</h1>
    <pre id="terminal"></pre>
    <form id="cmdForm" onsubmit="sendCommand(event)">
        <div class="input-group">
            <input type="text" id="cmdInput" placeholder="Digite comando (ex: python3 dark_brendon.py ou /help)..." autocomplete="off" autofocus>
            <button type="submit">Enviar</button>
        </div>
    </form>
    <div class="hints">Dica: Digite <b>python3 dark_brendon.py</b> para entrar no DarkOS.</div>

    <script>
        const term = document.getElementById('terminal');
        const input = document.getElementById('cmdInput');

        function fetchOutput() {
            fetch('/output')
                .then(res => res.json())
                .then(data => {
                    if (data.output !== term.innerText) {
                        term.innerText = data.output;
                        term.scrollTop = term.scrollHeight;
                    }
                });
        }

        setInterval(fetchOutput, 500);

        function sendCommand(e) {
            e.preventDefault();
            const cmd = input.value;
            fetch('/send', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({command: cmd})
            }).then(() => {
                input.value = '';
            });
        }
    </script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/output")
def get_output():
    with buffer_lock:
        # Limpa ANSI escape codes básicos se necessário ou manda cru
        text = output_buffer.decode("utf-8", errors="ignore")
    return {"output": text}

@app.route("/send", methods=["POST"])
def send_command():
    global output_buffer
    data = request.get_json()
    cmd = data.get("command", "") + "\n"
    try:
        os.write(master_fd, cmd.encode("utf-8"))
    except Exception as e:
        print("Erro ao enviar:", e)
    return {"status": "ok"}

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
