# IMPLEMENTATION JOURNAL — pymfp 0.1.0 → 1.0.0

> Structured work breakdown for the Mirror Frame Protocol reference implementation.
> Each phase is a release milestone. Each task is an atomic unit of work.
> Tasks are ordered by dependency — later tasks may depend on earlier ones within or across phases.

---

## Phase 1 — API Stabilization (0.2.0)

> Goal: Fix known bugs, clean the public API surface, wire orphaned components, lock the interface.

### 1.1 Fix `DeliveredMessage` duplicate field (B1)

**File:** `mfp/core/types.py:290-298`

The `message_id: MessageId` field is declared twice. The second declaration (line 298) shadows the first, breaking field ordering after `correlation_id`. Remove line 298.

```
Before: payload, sender, channel, message_id, correlation_id, message_id
After:  payload, sender, channel, message_id, correlation_id
```

**Tests:** Update any tests that construct `DeliveredMessage` with positional args if field order changes. Verify `correlation_id` default still works.

---

### 1.2 Fix README version claim (B2)

**File:** `README.md:160`

README says "Version: 0.4.0 (Production Ready)". Correct to "Version: 0.1.0 (Alpha)" to match `pyproject.toml` and `mfp/__init__.py`.

---

### 1.3 Fix crypto algorithm documentation (B3)

**Files:** `README.md:12`, and if accessible `../mfp-spec/README.md`

README claims "ChaCha20-Poly1305 AEAD with X25519 key exchange". The implementation uses AES-256-GCM (matching `spec.md` §6.5). Correct both READMEs. Keep X25519 mention for federation key rotation only.

---

### 1.4 Fix stale quickstart example (B4)

**File:** `README.md:38-75`

Current example has multiple errors:
- Agent callable takes `(channel_id, message)` — should take `(msg: DeliveredMessage) -> None`
- Calls `alice_handle.establish_channel(bob_handle.agent_id, symmetric_key=None)` — `AgentHandle` has no `establish_channel` method; use `runtime.establish_channel(alice_id, bob_id)`
- Uses `plaintext=` kwarg — correct parameter name is `payload=`

Rewrite to match actual API surface: `Runtime`, `bind`, `mfp_send`, `RuntimeConfig`, `establish_channel` on Runtime.

---

### 1.5 Fix quarantine double docstring (B5)

**File:** `mfp/runtime/quarantine.py:101-104`

A string literal sits in the function body after `log_audit_event()` and before `agent.state = AgentState.QUARANTINED`. Remove the orphan docstring fragment.

---

### 1.6 Fix ChannelId validation inconsistency

**Files:** `mfp/core/types.py:185`, `mfp/core/validation.py:118`

`types.py` validates `ChannelId` as 16 bytes. `validation.py:validate_channel_id()` validates 32 bytes. Reconcile — `ChannelId` is 16 bytes per the type definition and wire format (envelope uses 16-byte channel_id). Fix `validation.py` to expect 16 bytes.

**Tests:** Update `test_validation.py` (if it exists) or add tests for the corrected validation.

---

### 1.7 Fix Layer 1 / Layer 2 isolation breach (B6)

**File:** `mfp/agent/lifecycle.py:70-84`

`AgentHandle._require_state()` accesses `self._runtime._agents` (private attribute). Add a public method to Runtime:

```python
# In runtime.py
def check_agent_state(self, agent_id: AgentId) -> AgentState:
    """Layer 1: Return agent's current state."""
    record = self._lookup_agent(agent_id)
    return record.state
```

Then rewrite `_require_state()` to call `self._runtime.check_agent_state(self._agent_id)` instead of reaching into `_agents`.

**Tests:** Verify `AgentHandle` no longer accesses any `_runtime._` prefixed attributes. Existing lifecycle tests should still pass.

---

### 1.8 Export `AgentCallable` as stable type

**Files:** `mfp/runtime/pipeline.py:42`, `mfp/__init__.py`

`AgentCallable = Callable[[DeliveredMessage], None]` is defined in `pipeline.py` but not exported from the package. Add it to `__all__` in `mfp/__init__.py`. Also export `DeliveredMessage` — agents need it to type-annotate their callables.

---

### 1.9 Wire `DeduplicationTracker` into Runtime

**Files:** `mfp/runtime/runtime.py`, `mfp/runtime/deduplication.py`

`DeduplicationTracker` is fully implemented with tests but never called by Runtime.

Steps:
1. Add `_deduplication: DeduplicationTracker` field to `Runtime.__init__()` (with optional config)
2. In `Runtime.send()`, before calling `process_message()`, call `self._deduplication.is_duplicate(channel_id, message_id)`. If duplicate, raise `AgentError` with a new `DUPLICATE_MESSAGE` code.
3. In `Runtime.close_channel()`, call `self._deduplication.clear_channel(channel_id)`.
4. Add `DUPLICATE_MESSAGE` to `AgentErrorCode` enum in `types.py`.

**Note:** The message_id is generated inside `accept()` (stage 1 of pipeline), so deduplication must happen at the Runtime level for replay protection to work on externally-supplied IDs. Consider whether `send()` should accept an optional caller-supplied `message_id` for idempotency, or whether deduplication is purely internal.

**Tests:** Existing deduplication tests pass in isolation. Add integration test: send same message twice via Runtime, verify second is rejected.

---

### 1.10 Remove `establish_channel` from AgentHandle documentation

**File:** `docs/quickstart.md`, `docs/api-reference.md`

Ensure no documentation suggests agents can call `establish_channel`. It is a Layer 2 (admin) operation on `Runtime` only. `AgentHandle` exposes only: `send()`, `channels()`, `status()`.

---

### 1.11 ~~Split `RuntimeConfig` concerns~~ — DEFERRED TO 2.1

Deferred to Phase 2 (task 2.1). `RuntimeConfig` is used in 60+ places across tests and docs. The natural time to restructure is when adding `StorageConfig` in Phase 2, which already touches `RuntimeConfig`.

---

### 1.12 Add runtime version check API

**File:** `mfp/__init__.py`, `mfp/runtime/runtime.py`

Add `Runtime.protocol_version` property returning `(0, 2, 0)` tuple and `Runtime.wire_version` returning `0x0001`. Expose `__version__` and `PROTOCOL_VERSION` in `__init__.py __all__`.

---

### 1.13 Lock public API surface

**File:** `mfp/__init__.py`

Final `__all__` for 0.2.0:

```python
__all__ = [
    # Core
    "Runtime", "RuntimeConfig",
    # Agent lifecycle
    "AgentHandle", "bind", "unbind",
    # Protocol tools
    "mfp_send", "mfp_channels", "mfp_status",
    # Types
    "AgentId", "AgentCallable", "AgentStatus", "AgentError", "AgentErrorCode",
    "ChannelId", "ChannelInfo", "Receipt", "DeliveredMessage",
    # Version
    "__version__", "PROTOCOL_VERSION",
]
```

Document stability guarantees in `docs/api-reference.md`: everything in `__all__` is stable; everything else is internal.

---

## Phase 2 — Persistence (0.3.0)

> Goal: Wire StorageEngine into Runtime so state survives restarts.

### 2.1 Restructure `RuntimeConfig` and add `StorageConfig` (includes deferred 1.11)

**Files:** `mfp/runtime/pipeline.py`, `mfp/storage/engine.py`

Restructure `RuntimeConfig` by grouping its 13+ parameters into sub-configs (deferred from Phase 1 task 1.11):

```python
@dataclass(frozen=True)
class PipelineConfig:
    default_frame_depth: int = 4
    encoding_algorithm: bytes = b"aes-256-gcm"
    pipeline_timeout_seconds: float = 5.0

@dataclass(frozen=True)
class SecurityConfig:
    validation_failure_threshold: int = 5
    max_message_rate: int = 1000
    max_payload_size: int = 1_048_576
    agent_timeout_seconds: float = 30.0

@dataclass(frozen=True)
class ResourceConfig:
    max_channels_per_agent: int = 100
    max_agents: int = 10_000
    max_bilateral_channels: int = 100
    max_storage_size_mb: int = 1024

@dataclass(frozen=True)
class RuntimeConfig:
    deployment_id: bytes = b""
    instance_id: bytes = b""
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    resources: ResourceConfig = field(default_factory=ResourceConfig)
    storage: StorageConfig | None = None
    storage_timeout_seconds: float = 10.0
```

When `storage` is `None`, Runtime operates in memory-only mode (current behavior). When provided, Runtime creates a `StorageEngine` on init.

**Migration:** Keep the flat `RuntimeConfig` constructor working during 0.3.x by accepting both flat kwargs and sub-config objects. Update all 60+ test/doc usages to the new form in this task.

---

### 2.2 Initialize StorageEngine in Runtime constructor

**File:** `mfp/runtime/runtime.py`

In `Runtime.__init__()`:
1. If `config.storage` is not None, create `StorageEngine(config.storage)`
2. Store as `self._storage: StorageEngine | None`
3. On first init (no existing DB), call `save_runtime_meta()` with generated runtime identity

---

### 2.3 Persist agent bind/unbind operations

**File:** `mfp/runtime/runtime.py`

In `bind_agent()`: after creating `AgentRecord`, call `self._storage.save_agent(agent_id, state, runtime_id)` if storage is active.

In `unbind_agent()`: call `self._storage.delete_agent(agent_id)` or `self._storage.update_agent_state(agent_id, "terminated")`.

---

### 2.4 Persist channel lifecycle operations

**File:** `mfp/runtime/runtime.py`

In `establish_channel()`: call `self._storage.save_channel(channel, self._sg)`.

In `close_channel()`: call `self._storage.close_channel(channel_id, self._sg)`.

In `quarantine_channel()` / `restore_channel()`: call matching storage methods.

---

### 2.5 Persist ratchet state advancement on send

**File:** `mfp/runtime/runtime.py`

In `send()`, after successful pipeline execution and state advancement:
1. Call `self._storage.advance_channel(channel_id, new_local_state, new_sg)`
2. This must be atomic with the in-memory state update — if storage write fails, do NOT advance in-memory state

**Critical:** This is the hot path. Every message triggers a SQLite write. Benchmark to ensure acceptable latency. Consider batching or write-behind strategies if latency is unacceptable.

---

### 2.6 Persist Sg cache after recomputation

**File:** `mfp/runtime/runtime.py`

In `_recompute_sg()`: call `self._storage.save_sg_cache(new_sg)` if storage is active. This is already circuit-breaker protected in StorageEngine.

---

### 2.7 Persist agent counter for deterministic ID generation

**File:** `mfp/runtime/runtime.py`

`_generate_agent_id()` uses `self._agent_counter`. After incrementing, call `self._storage.increment_agent_counter(runtime_id)` to keep counter durable. On recovery, restore counter from `RuntimeMeta.agent_counter`.

---

### 2.8 Implement runtime recovery from storage

**File:** `mfp/runtime/runtime.py`

Add `Runtime.recover(storage: StorageEngine, agent_callables: dict[AgentId, AgentCallable]) -> Runtime`:

1. Call `storage.recover()` to get `RecoveryResult`
2. Reconstruct `RuntimeConfig` from `RuntimeMeta`
3. Reconstruct `AgentRecord` objects from `AgentRow` list — match callables from the provided dict
4. Reconstruct `Channel` objects from `ChannelRow` list
5. Rebuild `IncrementalSg` from channel states, verify against cached Sg
6. Restore `_agent_counter` from `RuntimeMeta.agent_counter`
7. Log recovery summary (agents restored, channels restored, Sg match status)

**Design decision:** Agent callables cannot be serialized. Recovery requires the caller to supply a mapping of `AgentId -> AgentCallable`. Agents whose callables are not provided remain in BOUND state (not ACTIVE).

---

### 2.9 Handle missing callables during recovery

**File:** `mfp/runtime/runtime.py`

During recovery, if an agent was ACTIVE but its callable is not in the recovery mapping:
- Set agent state to BOUND (functional but dormant)
- Log a warning: "Agent {id} recovered without callable — set to BOUND"
- Allow re-binding later via a new `Runtime.rebind_agent(agent_id, callable)` method

---

### 2.10 Add storage transaction safety to send path

**File:** `mfp/runtime/runtime.py`

The send path must be crash-safe:
1. Execute pipeline (pure computation — no side effects yet)
2. Persist new state to storage (atomic SQLite transaction)
3. Only THEN update in-memory state

If step 2 fails (storage error):
- Do NOT update in-memory state
- Raise `InfrastructureError` to caller
- Channel state remains at pre-send values
- Next send attempt uses same step number (idempotent)

---

### 2.11 Add in-memory to persistent migration path

**File:** `mfp/runtime/runtime.py`

Add `Runtime.enable_persistence(storage_config: StorageConfig)`:
1. Create StorageEngine
2. Snapshot current in-memory state (all agents, channels, Sg)
3. Write everything to storage in a single transaction
4. Set `self._storage` to the new engine
5. From this point forward, all mutations are persisted

This allows starting in-memory for tests/dev and upgrading to persistent mid-session.

---

### 2.12 E2E test: restart Runtime, verify channel state continuity

**File:** `tests/e2e/test_persistence_e2e.py` (new)

Test scenario:
1. Create Runtime with SQLite storage (temp file)
2. Bind two agents, establish channel, send 5 messages
3. Record channel step, Sl, Sg
4. Shut down Runtime
5. Create new Runtime, recover from same SQLite file
6. Verify: channel step matches, Sl matches, Sg matches
7. Send message 6 — verify it uses step=6 (not step=0)
8. Verify both agents can still communicate

---

### 2.13 E2E test: crash recovery mid-send

**File:** `tests/e2e/test_persistence_e2e.py`

Test scenario:
1. Create Runtime with storage
2. Bind agents, establish channel, send 3 messages
3. Simulate crash after storage write but before in-memory update (mock storage to succeed then kill Runtime)
4. Recover — verify storage has step=4, in-memory starts at step=4
5. Send next message — verify no step gap or duplicate

---

### 2.14 Benchmark: persistent vs in-memory send throughput

**File:** `tests/benchmark/test_persistence_benchmark.py` (new)

Measure:
- Messages/second with in-memory Runtime
- Messages/second with SQLite WAL storage
- Messages/second with SQLite WAL + at-rest encryption
- Latency percentiles (p50, p95, p99) for each mode

---

## Phase 3 — Federation Integration (0.4.0)

> Goal: Wire federation modules into Runtime so two runtimes can exchange messages over TCP.

### 3.1 Add bilateral channel registry to Runtime

**File:** `mfp/runtime/runtime.py`

Add:
- `_bilateral_channels: dict[bytes, BilateralChannel]` — keyed by bilateral_id
- `_cross_runtime_channels: dict[bytes, CrossRuntimeChannel]` — keyed by channel_id
- Resource limit check against `config.max_bilateral_channels`

---

### 3.2 Implement `Runtime.bootstrap_bilateral()` — deterministic mode

**File:** `mfp/runtime/runtime.py`

```python
def bootstrap_bilateral_deterministic(self, peer_runtime_id: RuntimeId) -> BilateralChannel:
```

1. Derive bilateral_id from sorted runtime IDs
2. Check if bilateral already exists (idempotent)
3. Call `bootstrap_deterministic(self.identity, peer_runtime_id)`
4. Create `BilateralChannel` with state, circuit breaker, rotation config
5. Register in `_bilateral_channels`
6. Persist to storage if active

---

### 3.3 Implement `Runtime.bootstrap_bilateral()` — ceremonial mode

**File:** `mfp/runtime/runtime.py`

```python
def bootstrap_bilateral_ceremonial(self, peer_runtime_id: RuntimeId, shared_secret: bytes) -> BilateralChannel:
```

Same as 3.2 but uses `bootstrap_ceremonial()` with DH-derived shared secret. Requires out-of-band key exchange.

---

### 3.4 Implement cross-runtime channel establishment

**File:** `mfp/runtime/runtime.py`

```python
def establish_cross_runtime_channel(
    self, local_agent: AgentId, remote_agent: AgentId,
    bilateral_id: bytes, depth: int = 4,
) -> ChannelId:
```

1. Validate local agent exists and is ACTIVE
2. Look up bilateral channel by bilateral_id
3. Create `CrossRuntimeChannel` linking local agent, remote agent, bilateral channel
4. Register in `_cross_runtime_channels`
5. The channel state uses bilateral ratchet (not local-only ratchet)

---

### 3.5 Add TRANSIT stage to message pipeline

**File:** `mfp/runtime/pipeline.py`

Add `transit_stage()` between VALIDATE and DECODE:

```python
def transit_stage(
    protocol_msg: ProtocolMessage,
    channel: CrossRuntimeChannel,
    bilateral: BilateralChannel,
    sender_runtime: RuntimeId,
) -> tuple[EnvelopeHeader, bytes]:
```

1. Build envelope header with channel_id, step, frame_depth, payload_len, sender_runtime
2. Assemble wire message
3. Return header + wire bytes for transport

For incoming messages, add `receive_transit()`:
1. Parse wire message
2. Validate envelope (magic, version, channel_id, sender)
3. Extract ProtocolMessage
4. Route to DECODE stage

---

### 3.6 Detect cross-runtime messages in `Runtime.send()`

**File:** `mfp/runtime/runtime.py`

In `send()`, after identifying the channel:
1. Check if channel_id is in `_cross_runtime_channels`
2. If yes: use cross-runtime frame sampling (`sample_frame_cross_runtime`) and route through TRANSIT stage
3. If no: use existing intra-runtime pipeline (no change)

---

### 3.7 Wire TCP transport into Runtime

**File:** `mfp/runtime/runtime.py`

Add:
- `_transport_server: TransportServer | None`
- `_connection_pool: ConnectionPool | None`

```python
async def start_federation(self, transport_config: TransportConfig):
    self._connection_pool = ConnectionPool(transport_config)
    self._transport_server = TransportServer(transport_config, self._handle_incoming_message)
    await self._transport_server.start()

async def stop_federation(self):
    if self._transport_server:
        await self._transport_server.stop()
    if self._connection_pool:
        await self._connection_pool.close_all()
```

---

### 3.8 Implement incoming message handler

**File:** `mfp/runtime/runtime.py`

```python
async def _handle_incoming_message(self, header: EnvelopeHeader, msg: ProtocolMessage):
```

1. Validate envelope against known bilateral channels
2. Look up cross-runtime channel by channel_id
3. Look up bilateral channel
4. Validate frame using bilateral state (deterministic cross-runtime frame)
5. Decode payload
6. Deliver to local agent
7. Advance bilateral state
8. Persist new state

---

### 3.9 Implement outgoing message transport

**File:** `mfp/runtime/runtime.py`

In `send()` for cross-runtime channels:
1. After TRANSIT stage produces wire bytes
2. Get or create connection to peer runtime via `_connection_pool.get_or_create(peer_id, host, port)`
3. Send wire bytes via `client.send(header, msg)`
4. On success: advance bilateral state, persist
5. On failure: increment circuit breaker, log error

---

### 3.10 Add TLS to TCP transport

**File:** `mfp/federation/transport.py`

Extend `TransportConfig`:
```python
tls_cert_path: str = ""
tls_key_path: str = ""
tls_ca_path: str = ""
require_client_cert: bool = False
```

In `TransportServer.start()`: wrap with `ssl.SSLContext` if TLS config provided.
In `TransportClient.connect()`: use `ssl=context` parameter.

Mutual TLS (mTLS) when `require_client_cert=True` — both sides present certificates.

---

### 3.11 Wire recovery protocol orchestration

**File:** `mfp/runtime/runtime.py`

Add recovery detection in `_handle_incoming_message()`:
1. If frame validation fails on a bilateral channel, enter recovery mode
2. Set bilateral channel status to "recovery"
3. Call `begin_recovery(bilateral_id, local_step)`
4. Send `RecoveryMessage` to peer
5. On receiving peer's `RecoveryMessage`, call `process_negotiation()`
6. Handle diagnosis:
   - SPURIOUS: resume normal operation
   - LOCAL_BEHIND: request missing frames from peer (resync forward)
   - LOCAL_AHEAD: send missing frames to peer (resync backward)
   - CORRUPTION/ESCALATE: quarantine bilateral channel, alert operator

---

### 3.12 Wire key rotation into bilateral channel lifecycle

**File:** `mfp/runtime/runtime.py`

Add rotation check in `send()` for cross-runtime channels:
1. After successful send, call `bilateral.increment_message_count()`
2. Check `bilateral.should_rotate()`
3. If rotation needed:
   - Generate ephemeral keypair
   - Send `RekeyRequest` to peer
   - Transition to INITIATING state
4. On receiving `RekeyAccept`:
   - Compute shared secret
   - Derive new bilateral state via `derive_rotated_bilateral_state()`
   - Apply at agreed step
   - Reset rotation trigger

---

### 3.13 Persist bilateral state to storage

**File:** `mfp/runtime/runtime.py`

After every bilateral state advancement:
1. Call `self._storage.save_bilateral(bilateral_row)`
2. On recovery, load bilateral channels and restore registries

---

### 3.14 Incorporate cross-runtime channels into Sg

**File:** `mfp/runtime/runtime.py`

Cross-runtime channels contribute to Sg through their bilateral state. When a bilateral channel advances:
1. Update the Merkle tree with the new bilateral ratchet state
2. Recompute Sg
3. This affects all subsequent intra-runtime frame sampling (Sg changed)

---

### 3.15 E2E test: two Runtimes exchanging messages over TCP

**File:** `tests/e2e/test_federation_live_e2e.py` (new)

Test scenario:
1. Create Runtime A and Runtime B with TCP transport configs (localhost, different ports)
2. Bootstrap bilateral channel (deterministic)
3. Establish cross-runtime channel: agent_a (on A) ↔ agent_b (on B)
4. Agent A sends message to agent B via `mfp_send`
5. Verify agent B receives plaintext
6. Agent B replies
7. Verify agent A receives reply
8. Check bilateral state advanced on both sides
9. Tear down

---

### 3.16 E2E test: federation recovery after simulated desync

**File:** `tests/e2e/test_federation_live_e2e.py`

Test scenario:
1. Set up two runtimes with bilateral channel
2. Exchange 5 messages successfully
3. Artificially desync bilateral state on Runtime B (set step behind)
4. Attempt message from A → B — frame validation fails
5. Verify recovery protocol activates
6. Verify recovery completes (diagnosis: LOCAL_BEHIND on B)
7. Resume normal messaging

---

### 3.17 E2E test: key rotation during active conversation

**File:** `tests/e2e/test_federation_live_e2e.py`

Test scenario:
1. Set up bilateral channel with low rotation threshold (10 messages)
2. Exchange 10 messages
3. Verify key rotation triggers
4. Exchange 10 more messages with new keys
5. Verify bilateral state has rotated keys
6. Verify old keys cannot decrypt new messages

---

## Phase 4 — Async Support (0.5.0)

> Goal: Async pipeline and agent callables for production LLM integration.

### 4.1 Define `AsyncAgentCallable` type

**File:** `mfp/runtime/pipeline.py`

```python
AsyncAgentCallable = Callable[[DeliveredMessage], Awaitable[None]]
```

Export from `mfp/__init__.py`.

---

### 4.2 Add async variant of `deliver_stage`

**File:** `mfp/runtime/pipeline.py`

```python
async def deliver_stage_async(
    payload, sender, channel_id, message_id,
    deliver: AsyncAgentCallable,
    correlation_id, agent_timeout_seconds,
) -> DeliveredMessage:
```

Uses `asyncio.wait_for()` instead of thread-based `with_timeout()`.

---

### 4.3 Add async `process_message` variant

**File:** `mfp/runtime/pipeline.py`

```python
async def process_message_async(...) -> PipelineResult:
```

Stages 1-5 remain synchronous (CPU-bound crypto). Stage 6 (DELIVER) uses `deliver_stage_async`. Wraps sync stages in `asyncio.to_thread()` if blocking is a concern.

---

### 4.4 Add `Runtime.send_async()` method

**File:** `mfp/runtime/runtime.py`

```python
async def send_async(self, sender: AgentId, channel_id: ChannelId, payload: bytes) -> Receipt:
```

Mirrors `send()` but uses `process_message_async()` internally. Handles async agent callables.

---

### 4.5 Add async agent binding

**File:** `mfp/runtime/runtime.py`

```python
def bind_agent(self, agent_callable: AgentCallable | AsyncAgentCallable) -> AgentId:
```

Detect if callable is async (inspect.iscoroutinefunction). Store flag in AgentRecord. Route to sync or async deliver stage accordingly.

---

### 4.6 Add async variants of `mfp_send`, `mfp_channels`, `mfp_status`

**File:** `mfp/agent/tools.py`

```python
async def mfp_send_async(handle: AgentHandle, channel_id: ChannelId, payload: bytes) -> Receipt:
async def mfp_channels_async(handle: AgentHandle) -> list[ChannelInfo]:
async def mfp_status_async(handle: AgentHandle) -> AgentStatus:
```

These delegate to `Runtime.send_async()` etc.

---

### 4.7 Integrate async pipeline with federation transport

**File:** `mfp/runtime/runtime.py`

Federation is already async (transport uses asyncio). Wire `send_async()` to use `await client.send()` for cross-runtime messages instead of blocking. This is the natural integration point.

---

### 4.8 Benchmark: async vs sync throughput

**File:** `tests/benchmark/test_async_benchmark.py` (new)

Measure:
- Sync pipeline: messages/second (single thread)
- Async pipeline: messages/second (single event loop)
- Async pipeline: messages/second with 10 concurrent senders
- Latency comparison (p50, p95, p99)

---

### 4.9 Add asyncio event loop management to Runtime

**File:** `mfp/runtime/runtime.py`

Runtime needs to manage its own event loop for federation and async agents:
1. `Runtime.start()` — create and start event loop in background thread
2. `Runtime.stop()` — stop event loop, join thread
3. Sync methods (`send`, `bind_agent`) work without an event loop
4. Async methods (`send_async`) require the loop

---

## Phase 5 — Spec Compliance (0.6.0)

> Goal: Close spec gaps, add conformance language, resolve open questions.

### 5.1 Add RFC 2119 conformance language to spec

**File:** `../mfp-spec/spec.md` (and all spec documents)

Add conformance section defining MUST/SHOULD/MAY per RFC 2119. Audit each requirement:
- Frame validation: MUST
- AES-256-GCM: MUST (only supported algorithm for 1.0)
- Ratchet advancement on every message: MUST
- Sg recomputation: MUST after any channel state change
- OS CSPRNG for intra-runtime jitter: MUST
- Frame cache: MAY
- Merkle tree optimization: MAY (compose_ordered is conformant alternative)

---

### 5.2 Define encoding algorithm registry

**File:** `../mfp-spec/spec.md` §6

Spec should define:
- Algorithm identifier format (byte string, e.g., `b"aes-256-gcm"`)
- Registry of supported algorithms (1.0: AES-256-GCM only)
- Negotiation during bilateral bootstrap (exchange supported algorithms, pick common)
- Fallback behavior (reject if no common algorithm)

Implementation: add `supported_algorithms` to `RuntimeConfig`. During bilateral bootstrap, exchange capabilities.

---

### 5.3 Define cross-runtime algorithm negotiation

**File:** `mfp/federation/bilateral.py`

Extend bootstrap to include algorithm negotiation:
1. Include `supported_algorithms` in bootstrap handshake
2. Peer responds with intersection
3. Select first common algorithm (ordered by preference)
4. Store selected algorithm in `BilateralChannel`
5. Use for all cross-runtime encoding on this bilateral

---

### 5.4 Define concurrency model in spec

**File:** `../mfp-spec/runtime-interface.md`

Spec should clarify:
- Messages on different channels MAY be processed concurrently
- Messages on the same channel MUST be processed in order (serialized)
- Sg recomputation is atomic with channel state advancement
- Bilateral state advancement is serialized per bilateral channel

---

### 5.5 Implement per-channel message ordering

**File:** `mfp/runtime/runtime.py`

Add per-channel locks to ensure messages on the same channel are serialized:
```python
_channel_locks: dict[bytes, threading.Lock]
```

In `send()`: acquire lock for channel_id before processing, release after state advancement. Different channels can proceed concurrently.

---

### 5.6 Define audit event schema in spec

**File:** `../mfp-spec/runtime-interface.md`

Define structured audit events:
- Event types: AGENT_BOUND, AGENT_UNBOUND, CHANNEL_ESTABLISHED, CHANNEL_CLOSED, MESSAGE_SENT, MESSAGE_DELIVERED, QUARANTINE_ACTIVATED, QUARANTINE_RESTORED, RECOVERY_STARTED, RECOVERY_COMPLETED, ROTATION_COMPLETED
- Required fields per event: timestamp, event_type, runtime_id, correlation_id
- Optional fields per event type (agent_id, channel_id, reason, etc.)
- Redaction rules: never log plaintext payloads, ratchet states, or encryption keys
- Retention requirements: SHOULD retain for 30 days minimum

---

### 5.7 Implement audit event schema

**File:** `mfp/observability/logging.py`

Formalize `log_audit_event()` to emit events matching the spec schema. Add:
- Structured event type enum
- Required field validation
- Automatic redaction of sensitive fields
- JSON schema for audit event format

---

### 5.8 Define version negotiation for wire format

**File:** `../mfp-spec/federation.md`

Define negotiation protocol:
1. Initiator sends `HELLO` with supported versions (list)
2. Responder replies with selected version
3. If no common version, responder sends `VERSION_MISMATCH` error
4. All subsequent messages use negotiated version

Implementation: extend bilateral bootstrap to include version negotiation before first message exchange.

---

### 5.9 Resolve OQ1: Minimum isolation requirements

**File:** `../mfp-spec/abstract.md`

Define tiers:
- **MUST (Level 1):** Agents cannot read/write ratchet state. Agents cannot forge frames. Agents cannot access other agents' channels.
- **SHOULD (Level 2):** Agents run in separate memory spaces (subprocess or container). Agent crashes do not affect Runtime.
- **MAY (Level 3):** Hardware isolation (TEE/SGX). Formal verification of isolation properties.

Document that pymfp 1.0 implements Level 1 only. Level 2+ is a future goal.

---

### 5.10 Resolve OQ2: Encoding algorithm registry

Covered by tasks 5.2 and 5.3.

---

### 5.11 Resolve OQ3: Distribution entropy floor

**File:** `../mfp-spec/spec.md` §5

Define:
- Minimum entropy requirement for CSPRNG: 256 bits
- Behavior when CSPRNG is unavailable: MUST raise `CSPRNGError`, MUST NOT fall back to weak randomness
- Health check: periodically verify CSPRNG availability
- Implementation: already handled by `primitives.py:random_bytes()` which raises `CSPRNGError`

---

### 5.12 Resolve OQ4: Federation recovery convergence

**File:** `../mfp-spec/federation.md` §7

Define:
- Recovery MUST converge within `max_attempts` iterations
- If step gap exceeds `max_step_gap`, MUST escalate (do not attempt infinite replay)
- CORRUPTION diagnosis MUST escalate immediately (same step, different hash = unrecoverable without operator)
- Define RESYNC algorithm: the behind peer requests frames from the ahead peer, replays them locally to catch up

---

## Phase 6 — Hardening (0.7.0–0.9.0)

> Goal: Production readiness — security, performance, operational maturity.

### 6.1 Security audit: cryptographic implementation review

Review all crypto operations in `mfp/core/primitives.py`:
- Verify HMAC-SHA-256 usage matches spec (key and message in correct positions)
- Verify AES-256-GCM nonce uniqueness guarantee (nonce derived from channel_id + step — unique if step never repeats per channel)
- Verify ChaCha20PRNG seed handling (zero nonce — acceptable for deterministic PRNG)
- Verify constant-time comparison is used where needed (frame validation, not used for HMAC verify — `cryptography` library handles internally)
- Check for timing side channels in frame sampling

---

### 6.2 Security audit: ratchet forward secrecy

Review `mfp/core/ratchet.py`:
- Verify one-way property: old Sl cannot be derived from new Sl
- Verify Sl is zeroed on channel close (`channels.py:close_channel` zeros state)
- Verify bilateral state zeroing on channel close
- Check: is frame data included in ratchet advancement? (Yes — `advance(Sl, frame)`)
- Check: can an attacker replay an old frame to force ratchet into known state? (No — frame depends on current Sl and Sg)

---

### 6.3 Security audit: storage at-rest encryption

Review `mfp/storage/crypto.py`:
- Verify nonce derivation is unique per cell (deterministic from cell_key + row_id + column_name)
- **Issue:** Deterministic nonce means re-encrypting the same value produces the same ciphertext. If an attacker observes ciphertext and it hasn't changed, they know the plaintext hasn't changed. Mitigation: include a version counter or timestamp in nonce derivation.
- Verify master key validation (checked in `validation.py:validate_master_key` — rejects all-zero)
- Verify AAD binding (row_id + column_name — prevents column swapping attacks)

---

### 6.4 Document trust model honestly

**File:** `docs/security.md`

Current state:
- Agents are trusted Python callables in the same process
- No memory isolation, no subprocess sandboxing
- `AgentHandle._require_state()` has been fixed (Phase 1) but agents share the process
- Spec isolation properties I1-I6 are NOT enforced at process level

Document:
- What IS guaranteed: cryptographic isolation (agents can't forge frames, can't read ratchet state via API)
- What IS NOT guaranteed: memory isolation (a malicious agent can read process memory)
- Recommendation: for untrusted agents, run each in a subprocess or container

---

### 6.5 Agent sandboxing: subprocess mode (design)

**File:** `docs/security.md`, `mfp/agent/sandbox.py` (new, design only)

Design document for subprocess agent mode:
- Each agent runs in a separate Python subprocess
- Communication via Unix domain socket or pipe
- `DeliveredMessage` serialized/deserialized across boundary
- Agent crash does not affect Runtime
- Memory isolation enforced by OS

This is a design document for 1.0; implementation is post-1.0.

---

### 6.6 Add comprehensive audit logging with redaction

**File:** `mfp/observability/logging.py`

Audit every state-changing operation:
- Agent bind/unbind
- Channel establish/close/quarantine/restore
- Message sent/delivered (log metadata, NOT payload)
- Bilateral bootstrap/advance/recovery/rotation

Redaction rules:
- Never log: `StateValue.data`, encryption keys, plaintext payloads, PRNG seeds
- Always log: agent_id, channel_id, step, operation, success/failure, duration
- Truncate IDs to 8 hex chars in non-debug mode

---

### 6.7 Add backpressure / flow control

**File:** `mfp/runtime/runtime.py`

When message rate exceeds capacity:
1. Per-agent rate limiting (already exists via `max_message_rate` — but counter never resets)
2. Fix: implement sliding window rate limiter (messages per second, not cumulative)
3. Per-channel flow control: if channel has N unacknowledged messages, pause sender
4. Global backpressure: if total pending messages exceed threshold, reject new sends with `RESOURCE_LIMIT_EXCEEDED`

---

### 6.8 Fix agent message counter (never resets)

**File:** `mfp/runtime/runtime.py`

Currently `agent.message_count` is incremented forever and checked against `max_message_rate`. This means once an agent hits the limit, it's permanently quarantined. Fix:
1. Implement sliding window: track timestamps of recent messages
2. Rate = messages in last 1 second
3. Reset counter on each check window

---

### 6.9 Performance benchmark under load

**File:** `tests/benchmark/test_load_benchmark.py` (new)

Scenarios:
- 100 agents, 1000 channels, 10,000 messages — measure throughput and latency
- Merkle tree with 1000 channels — measure Sg recomputation time
- Storage with 10,000 messages — measure SQLite write throughput
- Federation with 2 runtimes, 100 cross-runtime messages — measure end-to-end latency
- Frame cache hit rate under realistic workload

---

### 6.10 Add circuit breaker to storage operations

**File:** `mfp/runtime/runtime.py`

StorageEngine already has circuit breakers on critical methods. But Runtime doesn't react to circuit breaker state. Add:
1. If storage circuit breaker is OPEN, fall back to in-memory only mode
2. Log warning: "Storage circuit breaker open — operating in-memory"
3. When circuit breaker transitions to HALF_OPEN, attempt to sync state
4. When circuit breaker closes, resume persistence

---

### 6.11 Add connection rate limiting to transport

**File:** `mfp/federation/transport.py`

`TransportConfig.max_connection_rate` exists but is not enforced. Add token bucket rate limiter to `TransportServer._handle_connection()`:
1. Track connection timestamps
2. Reject connections exceeding rate limit
3. Log rate limit events

---

### 6.12 Add recovery timeout enforcement

**File:** `mfp/federation/recovery.py`

`RecoveryConfig.timeout_seconds` exists but `process_negotiation()` never checks elapsed time. Add:
1. Track recovery start time in `RecoveryState`
2. In `process_negotiation()`, check if elapsed > timeout_seconds
3. If timeout, transition to ESCALATED

---

### 6.13 Packaging: verify py.typed, classifiers, subpackage exports

**File:** `pyproject.toml`

Verify:
- `py.typed` marker file exists in `mfp/`
- Classifiers match actual maturity (Alpha for 0.x)
- All subpackages are included in build
- `mfp[federation]` optional dependency for `cryptography[x25519]` if needed
- Entry points for CLI (`mfp-server`)

---

### 6.14 Add schema migration support

**File:** `mfp/storage/schema.py`

Currently `_MIGRATIONS` dict is empty and `migrate()` raises if called. Before 1.0:
1. Design migration framework: versioned SQL scripts
2. Implement `migrate()` to run incremental migrations
3. Test: create v1 database, add v2 migration, verify upgrade works
4. Add migration for any schema changes made in Phases 1-5

---

## Phase 7 — Release (1.0.0)

> Goal: Stable, documented, conformant release.

### 7.1 Freeze public API with semver commitment

**File:** `mfp/__init__.py`, `docs/api-reference.md`

Document semver contract:
- `__all__` is the stable API surface
- Breaking changes only in major versions (2.0, 3.0, ...)
- Additions allowed in minor versions (1.1, 1.2, ...)
- Bug fixes in patch versions (1.0.1, 1.0.2, ...)
- Everything not in `__all__` is internal and may change without notice

---

### 7.2 Update all version references to 1.0.0

**Files:** `pyproject.toml`, `mfp/__init__.py`, `README.md`

Set `version = "1.0.0"` everywhere. Update classifier to `Development Status :: 5 - Production/Stable`.

---

### 7.3 Write migration guide from 0.x

**File:** `docs/migration-guide.md` (new)

Document all breaking changes from 0.1.0 to 1.0.0:
- `RuntimeConfig` restructured (sub-configs)
- `DeliveredMessage` field fix (if it affected serialization)
- `AgentCallable` now exported
- New error codes (`DUPLICATE_MESSAGE`)
- Storage integration (new config options)
- Federation API (new methods)
- Async variants (new methods, not breaking)

---

### 7.4 Resolve or explicitly defer all spec open questions

**File:** `../mfp-spec/abstract.md`

For each OQ:
- OQ1 (isolation): Resolved in 5.9 — document Level 1 compliance
- OQ2 (encoding registry): Resolved in 5.2 — AES-256-GCM mandatory, registry defined
- OQ3 (entropy floor): Resolved in 5.11 — 256-bit minimum, fail-closed
- OQ4 (recovery convergence): Resolved in 5.12 — bounded iterations, escalation

Mark each as RESOLVED or DEFERRED-TO-2.0 with rationale.

---

### 7.5 Final documentation pass

**Files:** All `docs/*.md` files

- Verify quickstart works end-to-end (copy-paste test)
- Verify API reference matches actual exports
- Verify architecture doc matches current module structure
- Verify security doc matches current trust model
- Update production guide with persistence and federation
- Update server guide with new config options
- Update contributing guide with new test patterns

---

### 7.6 Full test suite pass

Run `pytest` with all test categories:
```
pytest tests/ -v --tb=short --strict-markers
```

Verify:
- All unit tests pass
- All integration tests pass
- All E2E tests pass (including new persistence, federation, async tests)
- Benchmarks produce reasonable numbers
- No deprecation warnings from dependencies
- No uncovered critical paths

---

### 7.7 Tag and publish 1.0.0

```
git tag -a v1.0.0 -m "pymfp 1.0.0 — stable release"
git push origin v1.0.0
python -m build
twine upload dist/*
```

---

## Appendix A — Task Dependency Graph

```
Phase 1 (0.2.0) — no external deps, all independent except:
  1.9 depends on 1.1 (DeliveredMessage fix before adding DUPLICATE_MESSAGE code)
  1.11 depends on 1.8 (export AgentCallable before restructuring config)
  1.13 depends on all other Phase 1 tasks

Phase 2 (0.3.0) — depends on Phase 1 complete
  2.2 depends on 2.1
  2.3-2.7 depend on 2.2
  2.8 depends on 2.3, 2.4, 2.5, 2.6, 2.7
  2.9 depends on 2.8
  2.10 depends on 2.5
  2.11 depends on 2.2
  2.12-2.14 depend on 2.8

Phase 3 (0.4.0) — depends on Phase 2 complete
  3.1 first (registry)
  3.2, 3.3 depend on 3.1
  3.4 depends on 3.2 or 3.3
  3.5 depends on 3.4
  3.6 depends on 3.5
  3.7 depends on 3.1
  3.8 depends on 3.5, 3.7
  3.9 depends on 3.5, 3.7
  3.10 independent (transport layer)
  3.11 depends on 3.8
  3.12 depends on 3.9
  3.13 depends on 3.9
  3.14 depends on 3.6
  3.15-3.17 depend on 3.8, 3.9

Phase 4 (0.5.0) — depends on Phase 3 complete
  4.1 first (type definition)
  4.2-4.3 depend on 4.1
  4.4 depends on 4.3
  4.5 depends on 4.4
  4.6 depends on 4.4
  4.7 depends on 4.4, Phase 3
  4.8 depends on 4.4
  4.9 depends on 4.7

Phase 5 (0.6.0) — depends on Phase 4 complete
  All spec tasks (5.1-5.12) are independent of each other
  Implementation tasks depend on corresponding spec tasks

Phase 6 (0.7.0-0.9.0) — depends on Phase 5 complete
  Security audit tasks (6.1-6.4) are independent
  6.5 depends on 6.4
  6.6 depends on 5.6
  6.7 depends on 6.8
  6.9 depends on all other Phase 6 tasks (runs last)
  6.10-6.14 are independent

Phase 7 (1.0.0) — depends on all phases complete
  7.1 first (freeze API)
  7.2 depends on 7.1
  7.3 depends on 7.1
  7.4 depends on Phase 5
  7.5 depends on 7.2, 7.3
  7.6 depends on 7.5
  7.7 depends on 7.6
```

---

## Appendix B — Bug Tracker Cross-Reference

| ID | Phase | Task | Status |
|----|-------|------|--------|
| B1 | 1 | 1.1 | Open — DeliveredMessage duplicate field |
| B2 | 1 | 1.2 | Open — README version mismatch |
| B3 | 1 | 1.3 | Open — Crypto algorithm doc mismatch |
| B4 | 1 | 1.4 | Open — Stale quickstart example |
| B5 | 1 | 1.5 | Open — Quarantine double docstring |
| B6 | 1 | 1.7 | Open — Layer 1/2 isolation breach |
| — | 1 | 1.6 | Open — ChannelId validation inconsistency |
| I1 | 2 | 2.1–2.14 | Open — Storage not wired to Runtime |
| I2 | 3 | 3.1–3.17 | Open — Federation not wired to Runtime |
| I3 | 4 | 4.1–4.9 | Open — No async support |
| I4 | 6 | 6.4–6.5 | Open — No agent sandboxing |
| I5 | 1 | 1.8–1.13 | Open — API surface needs stabilization |
| I6 | 1 | 1.9 | Open — Deduplication not wired |
| S1 | 5 | 5.9–5.12 | Open — Spec open questions |
| S2 | 5 | 5.1 | Open — No conformance clause |
| S3 | 5 | 5.8 | Open — No version negotiation |
| S4 | 5 | 5.4–5.5 | Open — No concurrency model |
| S5 | 5 | 5.6–5.7 | Open — No observability contract |

---

*IMPLEMENTATION JOURNAL — Akil Abderrahim and Claude Opus 4.6*
