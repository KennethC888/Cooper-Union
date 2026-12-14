"""In-memory serial pair for tests (no hardware, no pyserial needed)."""
import queue
import time


class FakePort:
    def __init__(self, timeout=1.0):
        self.rx = queue.Queue()
        self.peer = None
        self.timeout = timeout

    def write(self, data):
        for b in bytes(data):
            self.peer.rx.put(b)
        return len(data)

    def read(self, n=1):
        out = bytearray()
        deadline = time.monotonic() + (self.timeout or 0)
        while len(out) < n:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                out.append(self.rx.get(timeout=remaining))
            except queue.Empty:
                break
        return bytes(out)

    def reset_input_buffer(self):
        while not self.rx.empty():
            self.rx.get_nowait()


def make_pair(timeout=1.0):
    a, b = FakePort(timeout), FakePort(timeout)
    a.peer, b.peer = b, a
    return a, b
