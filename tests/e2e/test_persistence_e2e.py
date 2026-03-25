"""E2E tests for Runtime persistence and recovery.

Tests that state survives Runtime shutdown and can be recovered
from SQLite storage with full channel state continuity.
"""

import os
import tempfile

from mfp import Runtime, RuntimeConfig, bind, mfp_send
from mfp.storage.engine import StorageConfig


def _make_config(db_path: str) -> RuntimeConfig:
    return RuntimeConfig(
        deployment_id=b"test-deploy" + b"\x00" * 21,
        instance_id=b"test-instance" + b"\x00" * 19,
        storage=StorageConfig(db_path=db_path, encrypt_at_rest=False),
    )


def _noop(msg):
    pass


class TestPersistenceRecovery:
    """Test that Runtime state survives shutdown and recovery."""

    def test_recover_agents_and_channels(self):
        """Bind agents, establish channel, shutdown, recover, verify."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)

            # Create and populate
            rt = Runtime(cfg)
            ha = bind(rt, _noop)
            hb = bind(rt, _noop)
            aid_a = ha.agent_id.value
            aid_b = hb.agent_id.value
            ch_id = rt.establish_channel(ha.agent_id, hb.agent_id)
            rt.shutdown()

            # Recover
            rt2 = Runtime.recover(cfg, {aid_a: _noop, aid_b: _noop})
            assert len(rt2._agents) == 2
            assert len(rt2._channels) == 1
            assert ch_id.value in rt2._channels
            rt2.shutdown()
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_recover_ratchet_state_continuity(self):
        """Send messages, shutdown, recover, verify step continues."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)

            rt = Runtime(cfg)
            ha = bind(rt, _noop)
            hb = bind(rt, _noop)
            aid_a = ha.agent_id.value
            aid_b = hb.agent_id.value
            ch_id = rt.establish_channel(ha.agent_id, hb.agent_id)

            for i in range(5):
                mfp_send(ha, ch_id, f"msg-{i}".encode())

            ch_before = rt._channels[ch_id.value]
            step_before = ch_before.state.step
            sl_before = ch_before.state.local_state.data
            sg_before = rt.global_state.value.data
            rt.shutdown()

            # Recover
            rt2 = Runtime.recover(cfg, {aid_a: _noop, aid_b: _noop})
            ch_after = rt2._channels[ch_id.value]

            assert ch_after.state.step == step_before
            assert ch_after.state.local_state.data == sl_before
            assert rt2.global_state.value.data == sg_before
            rt2.shutdown()
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_post_recovery_messaging(self):
        """After recovery, send another message at the correct step."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)

            rt = Runtime(cfg)
            ha = bind(rt, _noop)
            hb = bind(rt, _noop)
            aid_a = ha.agent_id.value
            aid_b = hb.agent_id.value
            ch_id = rt.establish_channel(ha.agent_id, hb.agent_id)

            for i in range(5):
                mfp_send(ha, ch_id, f"msg-{i}".encode())
            rt.shutdown()

            # Recover and send message 6
            rt2 = Runtime.recover(cfg, {aid_a: _noop, aid_b: _noop})
            receipt = rt2.send(rt2._channels[ch_id.value].agent_a, ch_id, b"msg-5")

            assert receipt.step == 5  # 0-indexed: messages 0-4 used steps 0-4
            assert rt2._channels[ch_id.value].state.step == 6
            rt2.shutdown()
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_recover_without_callable_downgrades_to_bound(self):
        """Agents without callables are recovered as BOUND, not ACTIVE."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)

            rt = Runtime(cfg)
            ha = bind(rt, _noop)
            hb = bind(rt, _noop)
            aid_a = ha.agent_id.value
            aid_b = hb.agent_id.value
            rt.establish_channel(ha.agent_id, hb.agent_id)
            rt.shutdown()

            # Recover with only one callable
            rt2 = Runtime.recover(cfg, {aid_a: _noop})
            from mfp.core.types import AgentState
            assert rt2._agents[aid_a].state == AgentState.ACTIVE
            assert rt2._agents[aid_b].state == AgentState.BOUND
            rt2.shutdown()
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_recover_sg_matches_after_multiple_channels(self):
        """Sg is correctly recomputed from multiple channels after recovery."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)

            rt = Runtime(cfg)
            handles = []
            for _ in range(4):
                handles.append(bind(rt, _noop))

            ids = {h.agent_id.value: _noop for h in handles}

            # Establish 3 channels
            ch1 = rt.establish_channel(handles[0].agent_id, handles[1].agent_id)
            ch2 = rt.establish_channel(handles[1].agent_id, handles[2].agent_id)
            ch3 = rt.establish_channel(handles[2].agent_id, handles[3].agent_id)

            # Send on each
            mfp_send(handles[0], ch1, b"a")
            mfp_send(handles[1], ch2, b"b")
            mfp_send(handles[2], ch3, b"c")

            sg_before = rt.global_state.value.data
            rt.shutdown()

            rt2 = Runtime.recover(cfg, ids)
            assert rt2.global_state.value.data == sg_before
            assert len(rt2._channels) == 3
            rt2.shutdown()
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_recover_quarantined_channel(self):
        """Quarantined channels are recovered with correct status."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)

            rt = Runtime(cfg)
            ha = bind(rt, _noop)
            hb = bind(rt, _noop)
            aid_a = ha.agent_id.value
            aid_b = hb.agent_id.value
            ch_id = rt.establish_channel(ha.agent_id, hb.agent_id)
            rt.quarantine_channel(ch_id, "test quarantine")
            rt.shutdown()

            rt2 = Runtime.recover(cfg, {aid_a: _noop, aid_b: _noop})
            from mfp.core.types import ChannelStatus
            assert rt2._channels[ch_id.value].status == ChannelStatus.QUARANTINED
            rt2.shutdown()
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_recover_empty_db_raises(self):
        """Recovery from empty database raises ValueError."""
        db = tempfile.mktemp(suffix=".db")
        try:
            cfg = _make_config(db)
            import pytest
            with pytest.raises(ValueError, match="empty"):
                Runtime.recover(cfg)
        finally:
            if os.path.exists(db):
                os.unlink(db)

    def test_recover_no_storage_raises(self):
        """Recovery without storage config raises ValueError."""
        import pytest
        cfg = RuntimeConfig()
        with pytest.raises(ValueError, match="storage"):
            Runtime.recover(cfg)
