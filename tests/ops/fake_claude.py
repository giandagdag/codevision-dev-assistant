"""Fix G44: a stand-in for what `subprocess.Popen` gives back. Nothing is started."""


class FakeClaude:
    def __init__(self, pid=5151, stdout="{}", stderr=""):
        self.pid, self.returncode, self.killed = pid, 0, False
        self._out = (stdout, stderr)

    def communicate(self, *args, **kwargs):
        return self._out

    def kill(self):
        self.killed = True

    def wait(self, *args, **kwargs):
        return self.returncode

    def poll(self):
        return self.returncode

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        return False
