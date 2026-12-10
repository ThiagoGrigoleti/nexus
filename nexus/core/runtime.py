import os
import shutil
import subprocess
import time
from pathlib import Path

from .contracts import Result
from .storage import BudgetExceeded, Conflict


class PermanentFailure(Exception):
    pass


class Context:
    def __init__(self, app, execution, token, raw, task, workdir):
        self.app, self.execution, self.token, self.raw = app, execution, token, raw
        self.task, self.workdir = task, workdir
        self.operation = app.registry.operations[execution.operation]
        self.agent = next(a for a in self.operation.agents if a.name == task.agent)

    def check(self):
        self.app.store.assert_active(self.execution.id, self.token)

    def remaining(self):
        return max(0, self.execution.deadline - time.time())

    def previous(self, task):
        return self.app.store.previous(self.execution, task)

    def file(self, task, name):
        return self.app.safe_path(self.previous(task).files[name])

    def editorial_feedback(self):
        return self.app.store.editorial_feedback(self.execution)

    def path(self, name):
        if Path(name).name != name:
            raise ValueError("Output must be a file name")
        return self.workdir / name

    def command(self, args):
        self.check()
        # Child processes receive only platform essentials and cannot inherit API keys.
        allowed = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "LANG", "LC_ALL"}
        env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
        with subprocess.Popen(args, cwd=self.workdir, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            try:
                while True:
                    self.check()
                    try:
                        output, _ = process.communicate(timeout=min(0.3, max(0.01, self.remaining())))
                    except subprocess.TimeoutExpired:
                        continue
                    if process.returncode:
                        raise OSError(f"{Path(args[0]).name} exit code {process.returncode}")
                    return output
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()


class Worker:
    def __init__(self, app):
        self.app = app

    def tick(self):
        if getattr(self.app, "scheduler", None) is not None:
            self.app.scheduler.tick()
        if getattr(self.app, "editorial", None) is not None:
            self.app.editorial.schedule()
        claim = self.app.store.claim()
        if claim is None:
            return False
        execution, token, raw = claim
        task = self.app.registry.workflow(execution.operation, execution.workflow).tasks[execution.cursor]
        workdir = self.app.store.root / "artifacts" / execution.operation / execution.id / token
        keep = False
        try:
            workdir = self.app.safe_path(workdir.relative_to(self.app.store.root))
            workdir.mkdir(parents=True, exist_ok=False)
            context = Context(self.app, execution, token, raw, task, workdir)
            context.check()
            result = task.handler(context) if task.handler else None
            context.check()
            if result is None and task.handler is None:
                self.app.store.finish(execution, token, task, {}, {})
                return True
            if not isinstance(result, Result):
                result = Result(result)
            record = task.schema.model_validate(result.record.model_dump(mode="json"))
            files = {}
            for name, path in result.files.items():
                resolved = path.resolve(strict=True)
                if not resolved.is_file() or not resolved.is_relative_to(workdir):
                    raise PermanentFailure("Artifact outside attempt directory")
                files[name] = resolved.relative_to(self.app.store.root).as_posix()
            keep = self.app.store.finish(execution, token, task, record.model_dump(mode="json"),
                                         files, result.retry_from) and bool(files)
        except (PermanentFailure, Conflict, BudgetExceeded, PermissionError) as exc:
            self.app.store.fail(execution.id, token, type(exc).__name__, retryable=False)
        except Exception as exc:
            self.app.store.fail(execution.id, token, type(exc).__name__)
        finally:
            if not keep and workdir.is_dir() and workdir.name == token:
                shutil.rmtree(workdir, ignore_errors=True)
        return True

    def serve(self, interval=0.5):
        try:
            while True:
                if not self.tick():
                    time.sleep(interval)
        except KeyboardInterrupt:
            return

