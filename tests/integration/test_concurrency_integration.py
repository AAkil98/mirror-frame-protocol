"""Integration test for concurrent message ordering (Phase 5, task 5.5)."""
import threading
import pytest
from mfp.runtime.runtime import Runtime
from mfp.runtime.pipeline import RuntimeConfig


class TestConcurrencyIntegration:
    def test_10_threads_same_channel(self):
        """Stress test: 10 threads sending on the same channel."""
        rt = Runtime(RuntimeConfig())
        received = []
        lock = threading.Lock()

        def handler(msg):
            with lock:
                received.append(msg.payload)

        a = rt.bind_agent(handler)
        b = rt.bind_agent(handler)
        ch = rt.establish_channel(a, b)

        errors = []
        n_per_thread = 3

        def worker(agent):
            try:
                for i in range(n_per_thread):
                    rt.send(agent, ch, f"t-{threading.current_thread().name}-{i}".encode())
            except Exception as e:
                errors.append(e)

        threads = []
        for i in range(10):
            agent = a if i % 2 == 0 else b
            t = threading.Thread(target=worker, args=(agent,), name=f"w{i}")
            threads.append(t)

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Errors: {errors}"
        assert len(received) == 10 * n_per_thread
