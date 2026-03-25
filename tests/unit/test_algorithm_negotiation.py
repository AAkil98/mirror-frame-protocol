"""Tests for algorithm negotiation (Phase 5, task 5.3)."""
import pytest
from mfp.federation.bilateral import BilateralChannel, negotiate_algorithm
from mfp.core.types import BilateralState, FederationError, RuntimeId, StateValue


def _make_bilateral_state() -> BilateralState:
    return BilateralState(
        ratchet_state=StateValue(b"\x01" * 32),
        shared_prng_seed=StateValue(b"\x02" * 32),
        step=0,
    )


class TestNegotiateAlgorithm:
    def test_common_algorithm(self):
        result = negotiate_algorithm(
            (b"aes-256-gcm",),
            (b"aes-256-gcm",),
        )
        assert result == b"aes-256-gcm"

    def test_no_common_algorithm(self):
        with pytest.raises(FederationError, match="No common encoding algorithm"):
            negotiate_algorithm(
                (b"aes-256-gcm",),
                (b"chacha20-poly1305",),
            )

    def test_preference_order(self):
        """First algorithm from local list that appears in peer list wins."""
        result = negotiate_algorithm(
            (b"aes-256-gcm", b"chacha20-poly1305"),
            (b"chacha20-poly1305", b"aes-256-gcm"),
        )
        assert result == b"aes-256-gcm"  # local preference wins

    def test_peer_only_algorithm(self):
        result = negotiate_algorithm(
            (b"aes-256-gcm", b"chacha20-poly1305"),
            (b"chacha20-poly1305",),
        )
        assert result == b"chacha20-poly1305"


class TestBilateralChannelAlgorithm:
    def test_default_algorithm(self):
        bc = BilateralChannel(
            bilateral_id=b"\x00" * 16,
            local_runtime=RuntimeId(StateValue(b"\x01" * 32)),
            peer_runtime=RuntimeId(StateValue(b"\x02" * 32)),
            state=_make_bilateral_state(),
        )
        assert bc.encoding_algorithm == b"aes-256-gcm"

    def test_custom_algorithm(self):
        bc = BilateralChannel(
            bilateral_id=b"\x00" * 16,
            local_runtime=RuntimeId(StateValue(b"\x01" * 32)),
            peer_runtime=RuntimeId(StateValue(b"\x02" * 32)),
            state=_make_bilateral_state(),
            encoding_algorithm=b"chacha20-poly1305",
        )
        assert bc.encoding_algorithm == b"chacha20-poly1305"
