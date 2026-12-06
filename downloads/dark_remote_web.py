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
        pre { background: #020617; color: #4ade80; padding: 15px; border-radius: 6px; border: 1px solid #1e293b; height: 350px; overflow-y: scroll; white-space: pre-wrap; word-wrap: break-word; font-size: 14px; }
        .input-group { display: flex; margin-top: 10px; gap: 10px; }
        input[type="text"] { flex: 1; background: #1e293b; color: #f8fafc; border: 1px solid #334155; padding: 12px; font-size: 16px; border-radius: 4px; }
        button { background: #e11d48; color: white; border: none; padding: 12px 24px; font-size: 16px; cursor: pointer; border-radius: 4px; font-weight: bold; }
        button:hover { background: #be123c; }
        .shortcuts { margin-top: 15px; background: #0f172a; padding: 12px; border-radius: 6px; border: 1px solid #1e293b; }
        .shortcuts h3 { margin: 0 0 10px 0; color: #38bdf8; font-size: 14px; text-align: center; }
        .btn-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px; }
        .shortcut-btn { background: #1e293b; color: #38bdf8; border: 1px solid #334155; padding: 8px 12px; border-radius: 4px; cursor: pointer; text-align: left; font-family: monospace; font-size: 13px; }
        .shortcut-btn:hover { background: #334155; color: #fff; border-color: #38bdf8; }
        .hints { margin-top: 10px; font-size: 13px; color: #94a3b8; text-align: center; }
    </style>
</head>
<body>
    <h1>DarkOS Terminal Compartilhado</h1>
    <pre id="terminal"></pre>
    <form id="cmdForm" onsubmit="sendCommand(event)">
        <div class="input-group">
            <input type="text" id="cmdInput" placeholder="Digite comando ou clique em um atalho abaixo..." autocomplete="off" autofocus>
            <button type="submit">Enviar</button>
        </div>
    </form>

    <div class="shortcuts">
        <h3>⚡ Comandos Rápidos (Clique para executar)</h3>
        <div class="btn-grid">
            <button class="shortcut-btn" onclick="runCmd('python3 dark_brendon.py')">▶ python3 dark_brendon.py</button>
            <button class="shortcut-btn" onclick="runCmd('ls -la')">📂 ls -la</button>
            <button class="shortcut-btn" onclick="runCmd('clear')">🧹 clear</button>
            <button class="shortcut-btn" onclick="runCmd('pwd')">📍 pwd</button>
        </div>
    </div>

    <div class="hints">Dica: Você pode digitar comandos normalmente ou clicar nos botões acima.</div>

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

        function runCmd(cmdStr) {
            fetch('/send', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({command: cmdStr})
            }).then(() => {
                input.focus();
            });
        }

        function sendCommand(e) {
            e.preventDefault();
            const cmd = input.value;
            runCmd(cmd);
            input.value = '';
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
