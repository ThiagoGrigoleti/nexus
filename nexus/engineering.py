"""Operator-invoked Codex worker for the office's localization ticket."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from .app import Nexus
from .core.storage import Conflict, dump


STATES = ("QUEUED", "CLAIMED", "RUNNING", "SUBMITTED", "REVIEWING", "ACCEPTED",
          "REVISION_REQUIRED", "FAILED", "BLOCKED", "CANCELLED")
TICKET = "engineering:dashboard-states-pt-v1"
TARGET = "federation-states.pt-BR.json"


def validate_labels(labels):
    if not isinstance(labels, dict) or set(labels) != set(STATES):
        raise ValueError("O resultado deve cobrir exatamente os dez estados")
    if any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ -]{1,44}", value)
           or value.upper() in STATES for value in labels.values()):
        raise ValueError("Rótulo inválido")
    if len(set(labels.values())) != len(STATES):
        raise ValueError("Cada estado precisa de um rótulo distinto")


def git(path, *args):
    return subprocess.run(["git", "-c", "core.hooksPath=NUL" if os.name == "nt" else "core.hooksPath=/dev/null",
                           "-c", "user.name=NEXUS", "-c", "user.email=nexus@localhost",
                           "-c", "commit.gpgSign=false", *args], cwd=path, check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


def reserve(store):
    with store.connect(True) as db:
        if db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]:
            raise Conflict("Parada de emergência ativa")
        row = db.execute("SELECT value FROM memory WHERE operation='editorial_notes' AND kind='episodic' AND key=?",
                         (TICKET,)).fetchone()
        prior = json.loads(row[0]) if row else {}
        if prior.get("state") == "submitted":
            return prior
        if prior.get("state") == "running" and time.time() - prior["started"] < 600:
            raise Conflict("Ticket já reservado")
        attempt = prior.get("attempt", 0) + 1
        if attempt > 3:
            raise Conflict("Limite de tentativas atingido")
        entry = {"state": "running", "started": time.time(), "attempt": attempt, "ticket": TICKET}
        db.execute("INSERT OR REPLACE INTO memory VALUES ('editorial_notes','episodic',?,?,?)",
                   (TICKET, dump(entry), time.time()))
        return entry


def execute(store):
    if os.environ.get("NEXUS_ENGINEERING_CHILD"):
        raise Conflict("Delegação recursiva desabilitada")
    executable = shutil.which("codex")
    if not executable:
        raise RuntimeError("Codex ausente")
    entry = reserve(store)
    if entry["state"] == "submitted":
        return entry
    try:
        checkout = store.root / "engineering" / f"dashboard-states-pt-v1-attempt-{entry['attempt']}"
        checkout.mkdir(parents=True, exist_ok=False)
        git(checkout, "init", "-b", "baseline")
        target = checkout / TARGET
        target.write_text("{}\n", encoding="utf-8")
        git(checkout, "add", TARGET)
        git(checkout, "commit", "-m", "Baseline de localização do escritório")
        git(checkout, "switch", "-c", "ticket/dashboard-states-pt-v1")
        schema = {"type": "object", "properties": {key: {"type": "string"} for key in STATES},
                  "required": list(STATES), "additionalProperties": False}
        schema_path = checkout / "schema.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        output = checkout / "response.json"
        command = [executable, "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
                   "-s", "read-only", "-c", 'approval_policy="never"', "-c", 'web_search="disabled"']
        for feature in ("apps", "plugins", "multi_agent", "multi_agent_v2", "shell_tool", "unified_exec"):
            command.extend(["--disable", feature])
        command.extend(["--output-schema", str(schema_path), "-o", str(output), "-"])
        environment = {k: v for k, v in os.environ.items() if k.upper() in
                       {"PATH", "SYSTEMROOT", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                        "TEMP", "TMP", "HOME", "PATHEXT", "COMSPEC", "PROGRAMFILES", "PROGRAMFILES(X86)"}}
        environment["NEXUS_ENGINEERING_CHILD"] = "1"
        prompt = ("Ticket NEXUS: produza um recurso JSON de localização para o painel de tarefas. "
                  "Traduza cada estado do schema para português do Brasil. CLAIMED significa assumida por um agente, "
                  "SUBMITTED aguarda revisão. Use rótulos distintos e curtos, sem pontuação. "
                  "Responda apenas com o objeto solicitado. A aplicação grava o resultado. Sem ferramentas ou delegação.")
        completed = subprocess.run(command, input=prompt, encoding="utf-8", errors="replace",
                                   capture_output=True, cwd=checkout, env=environment, timeout=240)
        if completed.returncode:
            # CLI stderr may contain environment details. Store only a non-sensitive classification.
            raise RuntimeError(f"Codex terminou com código {completed.returncode}")
        labels = json.loads(output.read_text(encoding="utf-8"))
        validate_labels(labels)
        target.write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        git(checkout, "add", TARGET)
        git(checkout, "diff", "--cached", "--check")
        git(checkout, "commit", "-m", "Traduz os estados das tarefas federadas para pt-BR")
        if git(checkout, "diff", "--name-only", "baseline..HEAD") != TARGET:
            raise RuntimeError("Escopo Git divergente")
        entry.update(state="submitted", branch="ticket/dashboard-states-pt-v1", commit=git(checkout, "rev-parse", "HEAD"),
                     artifact=str(target.relative_to(store.root)), sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                     validated_states=len(labels), additional_usd=0, approval="pending")
    except Exception as exc:
        entry.update(state="failed", error=type(exc).__name__ + ": " + str(exc)[:120])
        raise
    finally:
        entry["finished"] = time.time()
        store.remember("editorial_notes", "episodic", TICKET, entry)
    return entry


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Executa um ticket autorizado do NEXUS na conta ChatGPT local")
    parser.add_argument("ticket", choices=["dashboard-states-pt-v1"])
    parser.parse_args()
    print(json.dumps(execute(Nexus().store), ensure_ascii=False))
