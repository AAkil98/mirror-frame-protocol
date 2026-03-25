# MFP Seed Context — Post Phase 6 (Resuming at Phase 7)

> Handoff document for a fresh Claude session. Covers the current state of the pymfp implementation after Phases 1–6 are complete, and the remaining work (Phase 7) to reach 1.0.0.

---

## 1. What This Repo Is

**mirror-frame-protocol** — the reference Python implementation of the Mirror Frame Protocol (MFP), a structural integrity mechanism for LLM agent-to-agent communication. Published as `pymfp` on PyPI. Apache 2.0.

- `mfp/` — All implementation code (25 modules, ~9,800 LOC).
- `tests/` — 844 tests. All passing.
- `docs/` — Hand-written documentation (quickstart, architecture, API reference, security, production guide, server guide, contributing).

### Repo Constellation

| Repo | Visibility | Purpose |
|------|-----------|---------|
| `Madahub-dev/MFP` | **public** | This repo — Python implementation, ships as `pymfp` on PyPI |
| `Madahub-dev/mfp-spec` | **public** | Protocol specification (6 documents). Design authority. |

Local adjacent path: `../mfp-spec/` for spec cross-references.

**Version:** 0.1.0 (alpha). `pyproject.toml` says `Development Status :: 3 - Alpha`.

### Current Branch

**`phase-1/api-stabilization`** — contains all Phase 1–6 work. Not yet merged to `main`.

---

## 2. What's Been Done (Phases 1–6)

### Phase 1: API Stabilization — COMPLETE

All 6 known bugs fixed:
- **B1** — Removed duplicate `message_id` field from `DeliveredMessage` (`types.py`)
- **B2** — README version corrected from "0.4.0 (Production Ready)" to "0.1.0 (Alpha)"
- **B3** — Crypto algorithm docs corrected from ChaCha20-Poly1305 to AES-256-GCM
- **B4** — Quickstart example rewritten to match actual API (correct callable sig, `runtime.establish_channel`, `payload=`)
- **B5** — Orphan docstring removed from `quarantine.py`
- **B6** — `AgentHandle._require_state()` no longer accesses `_runtime._agents` directly; uses new `Runtime.check_agent_state()` public method
- **ChannelId validation** inconsistency fixed (32→16 bytes in `validation.py`)

API surface changes:
- `AgentCallable` and `DeliveredMessage` exported in `__all__`
- `AsyncAgentCallable` exported in `__all__`
- `PROTOCOL_VERSION` and `__version__` exported
- `Runtime.protocol_version` property added
- `DeduplicationTracker` wired into `Runtime.send()` and `close_channel()`
- All docs updated to remove non-existent `AgentHandle.establish_channel()`
- Stability contract documented: everything in `__all__` is stable

### Phase 2: Persistence — COMPLETE

Storage fully wired into Runtime:
- `StorageConfig` added to `RuntimeConfig` (defaults to `None` = in-memory)
- `StorageEngine` initialized in `Runtime.__init__()` when storage configured
- All state-mutating operations persist: `bind_agent`, `unbind_agent`, `establish_channel`, `close_channel`, `send` (ratchet advance + Sg), `quarantine_*`, `restore_*`
- `Runtime.recover()` classmethod restores agents, channels, Merkle tree, Sg from SQLite
- `Runtime.rebind_agent()` re-attaches callables to recovered agents
- `Runtime.enable_persistence()` migrates in-memory state to a new StorageEngine
- Storage write failure in send path logged but does not roll back (message already delivered)
- Storage closed on `Runtime.shutdown()`
- 8 E2E persistence tests + 4 persistence benchmarks
- Benchmark: ~1800 msg/s in-memory, ~1700 with WAL, ~1650 with WAL+encryption

### Phase 3: Federation Integration — CORE COMPLETE

Federation wired into Runtime:
- Bilateral channel registry (`_bilateral_channels`) and cross-runtime channel registry (`_cross_runtime_channels`) added to Runtime
- `Runtime.bootstrap_bilateral_deterministic()` and `Runtime.bootstrap_bilateral_ceremonial()` implemented (idempotent, persisted)
- `Runtime.establish_cross_runtime_channel()` links local agents to bilateral channels
- **TRANSIT stage** added to pipeline: `transit_stage()` wraps `ProtocolMessage` in 64-byte wire envelope
- `process_cross_runtime_outbound()` pipeline: ACCEPT→FRAME→ENCODE→VALIDATE→TRANSIT (no DECODE/DELIVER — peer handles those)
- `Runtime.send()` auto-detects cross-runtime channels and routes through federation path
- Cross-runtime messages produce wire bytes stored in `_pending_wire_messages`
- `Runtime.start_federation()` / `stop_federation()` async methods with `TransportServer` + `ConnectionPool`
- `Runtime._handle_incoming_message()` validates envelope, verifies frame, decodes, delivers to local agent
- `flush_pending_messages()` sends pending wire bytes via connection pool
- Bilateral state advanced and persisted after each cross-runtime send
- 7 federation E2E tests

**Deferred from Phase 3:**
- TLS on TCP transport (needs `TransportConfig` extension)
- Recovery orchestration loop (needs async event loop)
- Key rotation wiring (needs async event loop)
- Cross-runtime channel Sg incorporation (design decision needed)

### Phase 4: Async Support — COMPLETE

Full async pipeline:
- `AsyncAgentCallable = Callable[[DeliveredMessage], Awaitable[None]]` defined and exported
- `deliver_stage_async()` uses `asyncio.wait_for()` for timeout
- `process_message_async()` — stages 1–5 sync (CPU-bound crypto), stage 6 async deliver
- `Runtime.send_async()` auto-detects async callables via `AgentRecord.is_async` flag
- `bind_agent()` detects async callables via `inspect.iscoroutinefunction()`
- `AgentHandle.send_async()` added
- Async tool variants: `mfp_send_async`, `mfp_channels_async`, `mfp_status_async`
- 3 async benchmarks: sync ~1300 msg/s, async (async callable) ~4200 msg/s (3x faster — no thread timeout overhead)

### Phase 5: Spec Compliance — COMPLETE

Spec work (8 commits in mfp-spec repo, branch phase-5/spec-compliance):
- **5.1** — RFC 2119 conformance language added to all 6 spec docs (MUST/SHOULD/MAY)
- **5.2** — Encoding algorithm registry defined (spec.md §6.8): algorithm ID format, AES-256-GCM REQUIRED, cross-runtime negotiation rules
- **5.4** — Concurrency model defined (runtime-interface.md §4.9): per-channel serialization MUST, cross-channel concurrency MAY, Sg atomicity MUST
- **5.6** — Audit event schema defined (runtime-interface.md §9.6): 14 event types, required fields, 6 redaction rules
- **5.8** — Version negotiation protocol defined (federation.md §5.6): HELLO/VERSION_MISMATCH, once per bilateral channel
- **5.9** — OQ1 resolved: 3 isolation tiers (Level 1 MUST, Level 2 SHOULD, Level 3 MAY), pymfp 1.0 = Level 1
- **5.11** — OQ3 resolved: 256-bit CSPRNG entropy floor, CSPRNGError, no weak fallback (spec.md §5.7)
- **5.12** — OQ4 resolved: recovery convergence — max_attempts, CORRUPTION escalation, RESYNC algorithm (federation.md §7.6)
- **5.10** — OQ2 resolved: covered by 5.2+5.3

Implementation (3 commits):
- **5.3** — Algorithm negotiation: `negotiate_algorithm()`, `supported_algorithms` in RuntimeConfig, `encoding_algorithm` on BilateralChannel
- **5.5** — Per-channel message ordering: `_channel_locks` + `_sg_lock`, lock order channel->sg
- **5.7** — Audit event schema: `AuditEventType` enum (14 members), `_REQUIRED_FIELDS`, `_REDACTED_FIELDS`, rewritten `log_audit_event()` with validation + redaction

23 new tests (6 algorithm, 4 ordering, 13 audit).

### Phase 6: Hardening — COMPLETE

Security audits (tasks 6.1-6.3):
- Crypto implementation reviewed: HMAC, AES-GCM, ChaCha20, constant-time comparison all verified correct
- Ratchet forward secrecy reviewed: one-way property, state zeroing, frame inclusion all verified
- Storage at-rest encryption: **FIXED** deterministic nonce → random nonce (os.urandom), length-prefixed AAD

Bug fixes (tasks 6.7-6.8):
- **FIXED** rate limiter: sliding window replaces cumulative counter (agents no longer permanently quarantined)
- `check_rate_limit_window()` with 1-second sliding window

Audit wiring (task 6.6):
- 7 missing audit event calls wired: AGENT_UNBOUND, CHANNEL_ESTABLISHED, CHANNEL_CLOSED, MESSAGE_SENT, RESTORE_AGENT, RESTORE_CHANNEL, BILATERAL_BOOTSTRAP

Documentation (tasks 6.4-6.5):
- Trust model with 3 isolation tiers documented in docs/security.md
- Subprocess agent design overview (Level 2) included

Operational hardening (tasks 6.10-6.12):
- Storage circuit breaker reaction: `_storage_degraded` flag + warning on failure
- Connection rate limiting: sliding window in TransportServer
- Recovery timeout enforcement: `started_at` + timeout check in process_negotiation

Performance + packaging (tasks 6.9, 6.13-6.14):
- Load benchmarks: 100 agents, concurrent threads, Merkle recomputation
- py.typed included in package-data
- Schema migration framework: v1→v2 no-op migration proves framework works

---

## 3. Current Public API Surface

Defined in `mfp/__init__.py`:

```python
# Core
Runtime, RuntimeConfig

# Agent lifecycle
AgentHandle, bind, unbind

# Protocol tools (sync)
mfp_send, mfp_channels, mfp_status

# Protocol tools (async)
mfp_send_async, mfp_channels_async, mfp_status_async

# Types
AgentCallable, AsyncAgentCallable
AgentId, AgentStatus, AgentError, AgentErrorCode
ChannelId, ChannelInfo, DeliveredMessage, Receipt
PROTOCOL_VERSION, __version__
```

### RuntimeConfig Parameters

```python
@dataclass(frozen=True)
class RuntimeConfig:
    deployment_id: bytes = b""
    instance_id: bytes = b""
    default_frame_depth: int = 4
    validation_failure_threshold: int = 5
    max_message_rate: int = 1000
    max_payload_size: int = 1_048_576
    encoding_algorithm: bytes = b"aes-256-gcm"
    max_channels_per_agent: int = 100
    max_agents: int = 10_000
    max_bilateral_channels: int = 100
    max_storage_size_mb: int = 1024
    agent_timeout_seconds: float = 30.0
    pipeline_timeout_seconds: float = 5.0
    storage_timeout_seconds: float = 10.0
    storage: StorageConfig | None = None   # NEW — opt-in persistence
```

### Key Runtime Methods (added in Phases 1–5)

```python
# Layer 1 (agent-facing)
send(sender, channel_id, payload) -> Receipt
send_async(sender, channel_id, payload) -> Receipt     # NEW
get_channels(agent_id) -> list[ChannelInfo]
get_status(agent_id) -> AgentStatus
check_agent_state(agent_id) -> AgentState               # NEW

# Layer 2 (admin)
bind_agent(callable) -> AgentId          # detects sync/async
rebind_agent(agent_id, callable) -> None  # NEW — for recovery
unbind_agent(agent_id) -> None
establish_channel(agent_a, agent_b, depth) -> ChannelId
close_channel(channel_id) -> None
quarantine_agent/channel, restore_agent/channel

# Federation (Layer 2)
bootstrap_bilateral_deterministic(peer_runtime_id) -> BilateralChannel   # NEW
bootstrap_bilateral_ceremonial(peer_runtime_id, shared_secret) -> BilateralChannel  # NEW
establish_cross_runtime_channel(local_agent, remote_id, bilateral_id) -> ChannelId  # NEW
start_federation(transport_config) -> None  # async, NEW
stop_federation() -> None                   # async, NEW

# Persistence
recover(config, agent_callables) -> Runtime  # classmethod, NEW
enable_persistence(storage_config) -> None   # NEW
```

---

## 4. What's Built vs What's Wired (Updated)

| Component | Code Exists | Wired to Runtime | Notes |
|-----------|:-----------:|:----------------:|-------|
| Core pipeline (6 stages) | Yes | **Yes** | Working end-to-end |
| Async pipeline | **Yes** | **Yes** | **NEW** — 3x faster for async callables |
| Agent lifecycle | Yes | **Yes** | Full state machine, sync + async |
| Channel management | Yes | **Yes** | Establish, advance, close, query |
| Quarantine | Yes | **Yes** | Auto + manual, persisted |
| Merkle tree Sg | Yes | **Yes** | O(log N) incremental updates |
| Metrics / logging | Yes | **Yes** | Structured logging, counters |
| Deduplication | Yes | **Yes** | **FIXED** — wired into Runtime.send() |
| **StorageEngine** | Yes | **Yes** | **FIXED** — full persistence, recovery, migration |
| **Federation/bilateral** | Yes | **Yes** | **FIXED** — bootstrap, cross-runtime channels, TRANSIT |
| **TCP transport** | Yes | **Yes** | **FIXED** — start/stop_federation, incoming handler |
| **Wire format** | Yes | **Yes** | **FIXED** — used in cross-runtime pipeline |
| **Algorithm negotiation** | **Yes** | **Yes** | **NEW** — `negotiate_algorithm()`, per-bilateral |
| **Per-channel ordering** | **Yes** | **Yes** | **NEW** — `_channel_locks` + `_sg_lock`, lock order channel->sg |
| **Audit events** | **Yes** | **Yes** | **NEW** — 14 event types, validation + redaction |
| Circuit breakers | Yes | **Yes** | Used in bilateral + storage; storage degraded flag |
| Timeouts | Yes | **Yes** | Thread-based (sync) + asyncio (async) + recovery timeout |
| **Recovery protocol** | Yes | **No** | Logic exists, no orchestration loop |
| **Key rotation** | Yes | **No** | Trigger/session exist, not wired |
| Config validation | Yes | Partial | Used by server.py |
| Health checks | Yes | Partial | Probes exist, HTTP endpoint exists |
| Frame cache | Yes | **Yes** | For cross-runtime frames |
| TLS | **No** | **No** | Transport is plaintext TCP |
| **Rate limiting** | **Yes** | **Yes** | **NEW** — sliding window replaces cumulative counter |
| **Audit wiring** | **Yes** | **Yes** | **NEW** — 7 missing event calls wired |
| **Schema migration** | **Yes** | **Yes** | **NEW** — v1->v2 framework proven |
| **Connection rate limiting** | **Yes** | **Yes** | **NEW** — sliding window in TransportServer |

---

## 5. What Remains (Phase 7)

### Phase 7: Release (1.0.0) — NEXT

See `IMPLEMENTATION.md` tasks 7.1–7.7. Key items:
- Freeze public API with semver commitment
- Update version to 1.0.0 everywhere
- Migration guide from 0.x
- Resolve or defer all spec open questions
- Final documentation pass
- Full test suite pass
- Tag and publish

---

## 6. Spec Documents (mfp-spec) — unchanged

All 6 documents are marked `status: complete`. They are the design authority.

| Document | Scope |
|----------|-------|
| `abstract.md` | Protocol overview, 9 design decisions, 4 open questions |
| `spec.md` | Formal specification: frame space, ratchet, distribution, encoding, security bounds |
| `runtime-interface.md` | Runtime API: 3 layers, 6-stage lifecycle, channel model, quarantine |
| `agent-lifecycle.md` | Agent state machine: 6 states, transitions, binding/unbinding |
| `federation.md` | Cross-runtime: bilateral bootstrap, wire format, TRANSIT, recovery |
| `threat-model.md` | 3 trust boundaries, 5 attacker classes, 12+ attack vectors |

---

## 7. Spec Gaps — ALL RESOLVED (Phase 5)

- **S1** — ~~4 open questions not closed~~ All 4 resolved: OQ1 (isolation tiers), OQ2 (algorithm registry), OQ3 (entropy floor), OQ4 (recovery convergence)
- **S2** — ~~No RFC 2119 conformance clause~~ Added to all 6 spec docs (5.1)
- **S3** — ~~No version negotiation protocol~~ HELLO/VERSION_MISMATCH defined in federation.md §5.6 (5.8)
- **S4** — ~~No concurrency model defined~~ Per-channel serialization + Sg atomicity in runtime-interface.md §4.9 (5.4)
- **S5** — ~~No audit event schema~~ 14 event types + 6 redaction rules in runtime-interface.md §9.6 (5.6)

---

## 8. Crypto Constructions Reference

Unchanged from original — all in `mfp/core/primitives.py`:

| Operation | Function | Spec Reference |
|-----------|----------|---------------|
| Ratchet advance | `HMAC-SHA-256(key: Sl, msg: frame_bytes)` | spec.md S4.1 |
| Seed derivation | `HMAC-SHA-256(key: runtime_id, msg: agent_a \|\| agent_b \|\| channel_id)` | spec.md S4.2 |
| Global state | `SHA-256(Sl_1 \|\| Sl_2 \|\| ... \|\| Sl_n)` (canonical order) | spec.md S4.3 |
| Distribution seed | `HMAC-SHA-256(key: Sl, msg: encode_u64_be(t) \|\| Sg)` | spec.md S5.2 |
| Frame sampling | `ChaCha20(seed: ds).next_bytes(16) XOR CSPRNG(16)` per block | spec.md S5.3 |
| Encoding key | `HMAC-SHA-256(key: Sl, msg: "mfp-encoding-key" \|\| algorithm_id)` | spec.md S6.6 |
| Encoding nonce | `HMAC-SHA-256(key: encoding_key, msg: channel_id \|\| encode_u64_be(t))[:12]` | spec.md S6.5 |
| Payload encrypt | `AES-256-GCM(key, nonce, plaintext, aad: channel_id \|\| t)` | spec.md S6.5 |
| Bilateral seed | `HMAC-SHA-256(key: "mfp-bilateral", msg: runtime_a \|\| runtime_b)` | spec.md S7.4 |
| Agent identity | `SHA-256(runtime_id \|\| counter \|\| random_suffix)` | agent-lifecycle.md S4.3 |
| Runtime identity | `SHA-256(deployment_id \|\| instance_id)` | federation.md S9.2 |

---

## 9. Technology Stack

```yaml
language: Python 3.11+ (strict type annotations, py.typed)
crypto: cryptography>=42.0.0 (HMAC, SHA-256, ChaCha20, AES-GCM, X25519)
config: pyyaml>=6.0
storage: sqlite3 (stdlib)
test: pytest + pytest-asyncio + pytest-cov
lint: ruff
typecheck: mypy
build: setuptools + wheel (PEP 621 pyproject.toml)
package: pymfp (PyPI)
```

---

## 10. Conventions

### Commit Style

`<type>(<scope>): <subject>` + `Co-Authored-By: Claude Opus 4.6 (1M context) <noreply@anthropic.com>`

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`
Scopes: `core`, `runtime`, `agent`, `storage`, `federation`, `observability`, `config`, `server`, `api`

### Code Conventions

- **Module docstrings** cite the spec reference: `Maps to: spec.md §X.Y`
- **Pure core functions** — `mfp/core/` is stateless. Functions take values and return values.
- **Runtime owns state** — `mfp/runtime/runtime.py` is the single stateful engine (~1200 LOC now).
- **Agents never see internals** — `AgentHandle` delegates to Runtime public methods only.
- **Frozen dataclasses** for all protocol types. `Channel` is the sole mutable dataclass.
- **Error hierarchy** — `MFPError` base; `AgentError` (visible), `ValidationError` (invisible), `InfrastructureError` (invisible), `FederationError` (invisible).

### Test Organization

```
tests/unit/test_<module>.py          — one file per mfp/ module (614 tests)
tests/integration/test_<concern>.py  — cross-module integration (192 tests)
tests/e2e/test_<scenario>.py         — full lifecycle scenarios (42 tests)
tests/benchmark/test_<target>.py     — performance measurements (11 tests)
```

New test files added in Phases 1–5:
- `tests/e2e/test_persistence_e2e.py` — 8 tests (recovery, continuity, migration)
- `tests/e2e/test_federation_live_e2e.py` — 7 tests (bootstrap, wire, cross-runtime send)
- `tests/benchmark/test_persistence_benchmark.py` — 4 tests (WAL, encryption overhead)
- `tests/benchmark/test_async_benchmark.py` — 3 tests (sync vs async throughput)

---

## 11. Key Design Decisions (Updated)

- **AES-256-GCM** is the encoding algorithm. READMEs now corrected.
- **Merkle tree Sg** — O(log N) incremental. Both tree and `compose_ordered()` produce equivalent results.
- **Sync + Async** — the pipeline supports both. Async delivers 3x throughput for async callables. `bind_agent()` auto-detects.
- **Opt-in persistence** — `RuntimeConfig(storage=StorageConfig(...))` enables SQLite. Default is in-memory. `enable_persistence()` allows mid-session upgrade.
- **Library-first** — `server.py` composes the library. The library is the product.
- **Frame cache** (P3.2) — LRU for cross-runtime frames only.
- **Circuit breakers** — per-bilateral-channel and on storage operations.
- **No sandboxing** — agents are trusted Python callables. Spec isolation I1-I6 not enforced at process level. Pymfp 1.0 targets Level 1 isolation.
- **Deduplication wired** — `DeduplicationTracker` records message IDs in `send()`, clears on `close_channel()`.
- **Federation path** — cross-runtime channels detected in `send()`, routed through TRANSIT stage producing wire bytes. Both deterministic and ceremonial bootstrap supported.
- **Per-channel ordering** — `_channel_locks` dict ensures per-channel serialization (MUST per spec). `_sg_lock` ensures Sg atomicity. Lock order: channel lock first, then Sg lock.
- **Algorithm negotiation** — `negotiate_algorithm()` selects best common algorithm between runtimes. `supported_algorithms` in RuntimeConfig, `encoding_algorithm` stored per BilateralChannel.
- **Sliding window rate limiter** — cumulative counter replaced with 1-second sliding window (`check_rate_limit_window()`). Agents are no longer permanently quarantined after sustained use.
- **Random storage nonces** — storage at-rest encryption uses `os.urandom()` for nonces instead of deterministic derivation. Length-prefixed AAD for domain separation.
- **Recovery timeout enforcement** — `started_at` timestamp + timeout check in `process_negotiation()` prevents hung recovery sessions.

---

*MFP Seed Context — Akil Abderrahim and Claude Opus 4.6 — updated 2026-03-25 after Phase 6 completion*
