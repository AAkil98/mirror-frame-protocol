"""Benchmark: persistent vs in-memory send throughput.

Measures messages/second across three Runtime modes:
- In-memory only (no storage)
- SQLite WAL (no encryption)
- SQLite WAL + at-rest encryption
"""

import os
import tempfile
import time

from mfp import Runtime, RuntimeConfig, bind, mfp_send
from mfp.storage.engine import StorageConfig


def _noop(msg):
    pass


def _benchmark_send(config: RuntimeConfig, n: int = 200) -> dict:
    """Run n sends and return timing stats."""
    rt = Runtime(config)
    ha = bind(rt, _noop)
    hb = bind(rt, _noop)
    ch = rt.establish_channel(ha.agent_id, hb.agent_id)

    # Warm up
    mfp_send(ha, ch, b"warmup")

    start = time.perf_counter()
    for i in range(n):
        mfp_send(ha, ch, f"msg-{i}".encode())
    elapsed = time.perf_counter() - start

    rt.shutdown()
    return {
        "messages": n,
        "elapsed_s": elapsed,
        "msg_per_sec": n / elapsed,
    }


class TestPersistenceBenchmark:

    def test_in_memory_throughput(self):
        """Baseline: in-memory only."""
        cfg = RuntimeConfig()
        stats = _benchmark_send(cfg)
        assert stats["msg_per_sec"] > 50  # very conservative floor
        print(f"\nIn-memory: {stats['msg_per_sec']:.0f} msg/s ({stats['elapsed_s']:.3f}s)")

    def test_sqlite_wal_throughput(self):
        """SQLite WAL without encryption."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = RuntimeConfig(
                storage=StorageConfig(db_path=db, encrypt_at_rest=False),
            )
            stats = _benchmark_send(cfg)
            assert stats["msg_per_sec"] > 10  # storage adds latency
            print(f"\nSQLite WAL: {stats['msg_per_sec']:.0f} msg/s ({stats['elapsed_s']:.3f}s)")
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_sqlite_wal_encrypted_throughput(self):
        """SQLite WAL with at-rest encryption."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = RuntimeConfig(
                deployment_id=b"bench" + b"\x00" * 27,
                instance_id=b"bench" + b"\x00" * 27,
                storage=StorageConfig(
                    db_path=db,
                    encrypt_at_rest=True,
                    master_key=b"\xaa" * 32,
                ),
            )
            stats = _benchmark_send(cfg)
            assert stats["msg_per_sec"] > 10
            print(f"\nSQLite WAL+enc: {stats['msg_per_sec']:.0f} msg/s ({stats['elapsed_s']:.3f}s)")
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_in_memory_sqlite_throughput(self):
        """SQLite in-memory mode (StorageConfig with empty db_path)."""
        cfg = RuntimeConfig(
            storage=StorageConfig(db_path="", encrypt_at_rest=False),
        )
        stats = _benchmark_send(cfg)
        assert stats["msg_per_sec"] > 30
        print(f"\nSQLite :memory:: {stats['msg_per_sec']:.0f} msg/s ({stats['elapsed_s']:.3f}s)")
