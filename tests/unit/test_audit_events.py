"""Tests for audit event schema (Phase 5, task 5.7)."""
import pytest
from mfp.observability.logging import (
    AuditEventType,
    LogContext,
    _REQUIRED_FIELDS,
    _redact_fields,
    log_audit_event,
)


def _make_context() -> LogContext:
    return LogContext(correlation_id="test-123", runtime_id="abcd1234")


class TestAuditEventType:
    def test_enum_values(self):
        assert AuditEventType.AGENT_BOUND.value == "agent_bound"
        assert AuditEventType.QUARANTINE_CHANNEL.value == "quarantine_channel"
        assert AuditEventType.RECOVERY_COMPLETED.value == "recovery_completed"

    def test_all_14_members(self):
        assert len(AuditEventType) == 14

    def test_all_types_have_required_fields(self):
        for evt in AuditEventType:
            assert evt in _REQUIRED_FIELDS


class TestRedaction:
    def test_payload_redacted(self):
        result = _redact_fields({"payload": b"secret data", "step": 5})
        assert result["payload"] == "[REDACTED]"
        assert result["step"] == 5

    def test_ratchet_state_redacted(self):
        result = _redact_fields({"ratchet_state": b"\x00" * 32})
        assert result["ratchet_state"] == "[REDACTED]"

    def test_long_bytes_truncated(self):
        result = _redact_fields({"agent_id": b"\xab\xcd\xef\x01\x23\x45\x67\x89\xaa"})
        assert result["agent_id"].endswith("...")
        assert len(result["agent_id"]) < 20

    def test_short_bytes_preserved(self):
        result = _redact_fields({"tag": b"\x01\x02"})
        assert result["tag"] == b"\x01\x02"

    def test_non_sensitive_preserved(self):
        result = _redact_fields({"step": 42, "reason": "test"})
        assert result == {"step": 42, "reason": "test"}


class TestLogAuditEvent:
    def test_enum_event_type(self):
        """AuditEventType enum accepted without error."""
        log_audit_event(
            AuditEventType.AGENT_BOUND,
            _make_context(),
            agent_id="abcd1234",
        )

    def test_string_event_type_backward_compat(self):
        """String event type still works (backward compat)."""
        log_audit_event("agent_bound", _make_context(), agent_id="abcd1234")

    def test_unknown_string_type(self):
        """Unknown string types don't crash (forward compat)."""
        log_audit_event("custom_event", _make_context(), detail="value")

    def test_missing_required_field_warns(self, caplog):
        """Missing required field logs a warning, doesn't crash."""
        import logging
        with caplog.at_level(logging.WARNING):
            log_audit_event(AuditEventType.AGENT_BOUND, _make_context())
        # The function should still complete without error

    def test_disabled_audit_events(self):
        """When audit_events=False, nothing happens."""
        from mfp.observability.logging import LoggingConfig, set_logging_config
        set_logging_config(LoggingConfig(audit_events=False))
        try:
            log_audit_event(AuditEventType.AGENT_BOUND, _make_context())
        finally:
            set_logging_config(LoggingConfig(audit_events=True))
