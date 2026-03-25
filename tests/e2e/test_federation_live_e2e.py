"""E2E tests for federation — cross-runtime message exchange.

Tests bilateral bootstrap, cross-runtime channels, outbound pipeline,
wire message production, and bilateral state advancement.
"""

from mfp import Runtime, RuntimeConfig, bind
from mfp.core.types import RuntimeId
from mfp.federation.wire import parse_wire_message


def _noop(msg):
    pass


def _make_runtime(label: str) -> Runtime:
    dep = (label * 32)[:32].encode()
    inst = (label.upper() * 32)[:32].encode()
    return Runtime(RuntimeConfig(deployment_id=dep, instance_id=inst))


class TestFederationLive:
    """End-to-end federation tests without actual TCP (wire-level)."""

    def test_deterministic_bootstrap_produces_matching_state(self):
        """Two runtimes bootstrapping deterministically get identical bilateral state."""
        rt_a = _make_runtime("alice-rt")
        rt_b = _make_runtime("bob-rt")

        bc_a = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)
        bc_b = rt_b.bootstrap_bilateral_deterministic(rt_a.runtime_id)

        assert bc_a.bilateral_id == bc_b.bilateral_id
        assert bc_a.state.ratchet_state.data == bc_b.state.ratchet_state.data
        assert bc_a.state.shared_prng_seed.data == bc_b.state.shared_prng_seed.data
        assert bc_a.state.step == bc_b.state.step == 0

        rt_a.shutdown()
        rt_b.shutdown()

    def test_ceremonial_bootstrap_with_shared_secret(self):
        """Ceremonial bootstrap produces matching state from DH shared secret."""
        from mfp.federation.bilateral import generate_dh_keypair, compute_shared_secret

        rt_a = _make_runtime("alpha")
        rt_b = _make_runtime("beta")

        # DH exchange
        priv_a, pub_a = generate_dh_keypair()
        priv_b, pub_b = generate_dh_keypair()
        secret_a = compute_shared_secret(priv_a, pub_b)
        secret_b = compute_shared_secret(priv_b, pub_a)
        assert secret_a == secret_b

        bc_a = rt_a.bootstrap_bilateral_ceremonial(rt_b.runtime_id, secret_a)
        bc_b = rt_b.bootstrap_bilateral_ceremonial(rt_a.runtime_id, secret_b)

        assert bc_a.bilateral_id == bc_b.bilateral_id
        assert bc_a.state.ratchet_state.data == bc_b.state.ratchet_state.data

        rt_a.shutdown()
        rt_b.shutdown()

    def test_cross_runtime_send_produces_wire_bytes(self):
        """Sending on a cross-runtime channel produces valid wire bytes."""
        rt_a = _make_runtime("sender")
        rt_b = _make_runtime("receiver")

        bc = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)

        ha = bind(rt_a, _noop)
        remote_agent_id = b"\xbb" * 32
        ch_id = rt_a.establish_cross_runtime_channel(
            ha.agent_id, remote_agent_id, bc.bilateral_id,
        )

        receipt = rt_a.send(ha.agent_id, ch_id, b"hello federation")

        assert receipt.step == 0
        assert len(rt_a._pending_wire_messages) == 1

        peer_id, wire_bytes = rt_a._pending_wire_messages[0]
        assert len(wire_bytes) > 64  # at least envelope header

        # Parse wire bytes
        header, proto_msg = parse_wire_message(wire_bytes)
        assert header.frame_depth >= 2
        assert header.payload_len > 0

        rt_a.shutdown()
        rt_b.shutdown()

    def test_bilateral_state_advances_after_send(self):
        """Bilateral state step increments after each cross-runtime send."""
        rt_a = _make_runtime("adv-a")
        rt_b = _make_runtime("adv-b")

        bc = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)
        assert bc.state.step == 0

        ha = bind(rt_a, _noop)
        ch_id = rt_a.establish_cross_runtime_channel(
            ha.agent_id, b"\xcc" * 32, bc.bilateral_id,
        )

        for i in range(5):
            rt_a.send(ha.agent_id, ch_id, f"msg-{i}".encode())

        assert bc.state.step == 5
        assert len(rt_a._pending_wire_messages) == 5

        rt_a.shutdown()
        rt_b.shutdown()

    def test_multiple_cross_runtime_channels_on_same_bilateral(self):
        """Multiple agent channels can share a single bilateral channel."""
        rt_a = _make_runtime("multi-a")
        rt_b = _make_runtime("multi-b")

        bc = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)

        ha1 = bind(rt_a, _noop)
        ha2 = bind(rt_a, _noop)

        ch1 = rt_a.establish_cross_runtime_channel(
            ha1.agent_id, b"\xd1" * 32, bc.bilateral_id,
        )
        ch2 = rt_a.establish_cross_runtime_channel(
            ha2.agent_id, b"\xd2" * 32, bc.bilateral_id,
        )

        assert ch1.value != ch2.value
        assert len(bc.cross_runtime_channels) == 2

        rt_a.send(ha1.agent_id, ch1, b"from agent 1")
        rt_a.send(ha2.agent_id, ch2, b"from agent 2")

        assert bc.state.step == 2
        assert len(rt_a._pending_wire_messages) == 2

        rt_a.shutdown()
        rt_b.shutdown()

    def test_bootstrap_is_idempotent(self):
        """Bootstrapping the same bilateral twice returns the same object."""
        rt_a = _make_runtime("idem-a")
        rt_b = _make_runtime("idem-b")

        bc1 = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)
        bc2 = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)

        assert bc1 is bc2
        assert len(rt_a._bilateral_channels) == 1

        rt_a.shutdown()
        rt_b.shutdown()

    def test_wire_message_roundtrip(self):
        """Wire bytes produced by sender can be parsed back into valid structure."""
        rt_a = _make_runtime("wire-a")
        rt_b = _make_runtime("wire-b")

        bc = rt_a.bootstrap_bilateral_deterministic(rt_b.runtime_id)
        ha = bind(rt_a, _noop)
        ch_id = rt_a.establish_cross_runtime_channel(
            ha.agent_id, b"\xee" * 32, bc.bilateral_id,
        )

        rt_a.send(ha.agent_id, ch_id, b"roundtrip payload")

        _, wire_bytes = rt_a._pending_wire_messages[0]
        header, proto_msg = parse_wire_message(wire_bytes)

        # Verify structure
        assert len(proto_msg.frame_open.blocks) == header.frame_depth
        assert len(proto_msg.frame_close.blocks) == header.frame_depth
        assert len(proto_msg.encoded_payload) == header.payload_len

        # Verify mirror property
        assert proto_msg.frame_close == proto_msg.frame_open.mirror()

        rt_a.shutdown()
        rt_b.shutdown()
