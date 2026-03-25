"""Benchmark: async vs sync pipeline throughput."""

import asyncio
import time

import pytest

from mfp import Runtime, RuntimeConfig, bind


def _noop_sync(msg):
    pass


async def _noop_async(msg):
    pass


class TestAsyncBenchmark:

    def test_sync_pipeline_throughput(self):
        """Baseline: sync pipeline."""
        rt = Runtime(RuntimeConfig())
        ha = bind(rt, _noop_sync)
        hb = bind(rt, _noop_sync)
        ch = rt.establish_channel(ha.agent_id, hb.agent_id)

        n = 200
        rt.send(ha.agent_id, ch, b"warmup")

        start = time.perf_counter()
        for i in range(n):
            rt.send(ha.agent_id, ch, f"msg-{i}".encode())
        elapsed = time.perf_counter() - start

        rate = n / elapsed
        assert rate > 50
        print(f"\nSync: {rate:.0f} msg/s ({elapsed:.3f}s)")
        rt.shutdown()

    @pytest.mark.asyncio
    async def test_async_pipeline_throughput(self):
        """Async pipeline with async agent callable."""
        rt = Runtime(RuntimeConfig())
        ha = bind(rt, _noop_sync)  # sender is sync
        hb = bind(rt, _noop_async)  # receiver is async
        ch = rt.establish_channel(ha.agent_id, hb.agent_id)

        n = 200
        await rt.send_async(ha.agent_id, ch, b"warmup")

        start = time.perf_counter()
        for i in range(n):
            await rt.send_async(ha.agent_id, ch, f"msg-{i}".encode())
        elapsed = time.perf_counter() - start

        rate = n / elapsed
        assert rate > 50
        print(f"\nAsync: {rate:.0f} msg/s ({elapsed:.3f}s)")
        rt.shutdown()

    @pytest.mark.asyncio
    async def test_async_with_sync_callable_throughput(self):
        """Async send path with sync agent callable (should use sync pipeline)."""
        rt = Runtime(RuntimeConfig())
        ha = bind(rt, _noop_sync)
        hb = bind(rt, _noop_sync)
        ch = rt.establish_channel(ha.agent_id, hb.agent_id)

        n = 200
        await rt.send_async(ha.agent_id, ch, b"warmup")

        start = time.perf_counter()
        for i in range(n):
            await rt.send_async(ha.agent_id, ch, f"msg-{i}".encode())
        elapsed = time.perf_counter() - start

        rate = n / elapsed
        assert rate > 50
        print(f"\nAsync (sync callable): {rate:.0f} msg/s ({elapsed:.3f}s)")
        rt.shutdown()
