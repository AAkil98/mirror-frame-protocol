"""Tests for per-channel message ordering locks (Phase 5, task 5.5)."""
import threading
import time
import pytest
from mfp.runtime.runtime import Runtime
from mfp.runtime.pipeline import RuntimeConfig


class TestChannelOrderingLocks:
    def test_concurrent_sends_same_channel_serialized(self):
        """Two threads sending on the same channel produce sequential steps."""
        rt = Runtime(RuntimeConfig())
        received = []

        def handler(msg):
            received.append(msg.payload)

        a = rt.bind_agent(handler)
        b = rt.bind_agent(handler)
        ch = rt.establish_channel(a, b)

        errors = []

        def send_messages(agent, n):
            try:
                for i in range(n):
                    rt.send(agent, ch, f"msg-{agent.value.hex()[:4]}-{i}".encode())
            except Exception as e:
                errors.append(e)

        t1 = threading.Thread(target=send_messages, args=(a, 5))
        t2 = threading.Thread(target=send_messages, args=(b, 5))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        assert not errors, f"Errors during concurrent sends: {errors}"
        assert len(received) == 10

    def test_concurrent_sends_different_channels(self):
        """Two threads sending on different channels both succeed."""
        rt = Runtime(RuntimeConfig())
        received_1 = []
        received_2 = []

        def handler1(msg):
            received_1.append(msg.payload)

        def handler2(msg):
            received_2.append(msg.payload)

        a = rt.bind_agent(handler1)
        b = rt.bind_agent(handler1)
        c = rt.bind_agent(handler2)
        d = rt.bind_agent(handler2)
        ch1 = rt.establish_channel(a, b)
        ch2 = rt.establish_channel(c, d)

        errors = []

        def send_on_ch(agent, channel, n):
            try:
                for i in range(n):
                    rt.send(agent, channel, f"msg-{i}".encode())
            except Exception as e:
                errors.append(e)

        t1 = threading.Thread(target=send_on_ch, args=(a, ch1, 5))
        t2 = threading.Thread(target=send_on_ch, args=(c, ch2, 5))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        assert not errors
        assert len(received_1) == 5
        assert len(received_2) == 5

    def test_lock_cleaned_up_on_close(self):
        """Channel lock is removed when channel is closed."""
        rt = Runtime(RuntimeConfig())
        a = rt.bind_agent(lambda msg: None)
        b = rt.bind_agent(lambda msg: None)
        ch = rt.establish_channel(a, b)

        # Send to create the lock
        rt.send(a, ch, b"test")
        assert ch.value in rt._channel_locks

        rt.close_channel(ch)
        assert ch.value not in rt._channel_locks
