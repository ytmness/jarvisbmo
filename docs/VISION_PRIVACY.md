# Vision Privacy

Date: 2026-08-08

## Principles

1. **Screen pixels ephemeral by default** (ADR-0083).
2. **SQLite metadata-only** for vision tables (ADR-0009 pattern).
3. **No historical image retrieval** — no PNG endpoints.
4. **Separate capture vs AI release** — local snapshot ≠ model upload.

## Ephemeral pixels

| Stage | Behavior |
|-------|----------|
| Capture | PNG bytes live in backend `_captures` dict + `CaptureResult.image` |
| No `release_to_ai` | `ScreenCaptureService._dispose_capture()` clears bytes immediately after inspect |
| With release | Image forwarded to Cursor adapter; backend disposed after send |
| Backend `dispose(capture_id)` | Removes in-memory PNG; sets `capture.image = None` |

`ProviderImage.data_base64` on `CaptureResult` is marked transient in contracts — never written to SQLite.

## SQLite — metadata only

Migration: `services/jarvis-core/src/jarvis_core/persistence/migrations/0009_vision_metadata.sql`

| Table | Stores | Does **not** store |
|-------|--------|---------------------|
| `vision_captures` | ids, hash, dims, backend_id, timestamps | PNG bytes, base64 |
| `vision_context_packs` | pack metadata, truncation flags | Full UIA trees, image bodies |
| `vision_analyses` | observation ids, summary length | Full model observations text |
| `vision_capabilities` | probe status, model_id, evidence ref | Challenge images |

Persistence via events in `app.py`: `vision.capture.completed`, `vision.context.created`.

Audit allowlist includes `vision.capture.*`, `vision.context.*`, `vision.analysis.*`, `vision.grounding.*`, `vision.capability.recorded` — with standard `DROP_KEYS` redaction.

## Tmp cleanup

| Mechanism | Path / rule |
|-----------|-------------|
| Ephemeral write | `write_ephemeral_tmp()` under `data/runtime/vision/tmp/` |
| Immediate delete | `delete_immediately()` after transcode steps |
| Stale sweep | `ScreenCaptureService.cleanup_stale_tmp(max_age_hours=24)` |

`vision_real` tests verify no persistent PNG artifacts outside approved test paths.

## API privacy

- `GET /v1/vision/captures/{id}/metadata` — hash/dims/backend only.
- **No** `GET .../image` or PNG routes (test: `test_no_png_image_endpoint`).
- `POST /v1/vision/dev/save-test-capture` — **fake mode only**; 403 in real/windows modes outside pytest.

## Adversarial posture

Visual prompt injection content is labeled untrusted; it must not expand permissions or invoke tools (see [THREAT_MODEL_PHASE_9.md](THREAT_MODEL_PHASE_9.md)).

## Tests

| Suite | Coverage |
|-------|----------|
| `tests/integration/test_phase9_vision.py::test_sqlite_metadata_has_no_image_bytes` | No PNG in DB |
| `tests/security/test_phase9_vision_privacy.py` | Sensitive deny, capability gate, injection |
| `tests/fixtures/vision_windows.py::assert_no_png_in_sqlite` | Magic-byte scan |

## Related

[SCREEN_CAPTURE_POLICY.md](SCREEN_CAPTURE_POLICY.md), [VISUAL_CONTEXT_PACK.md](VISUAL_CONTEXT_PACK.md), [MEMORY_POLICY.md](MEMORY_POLICY.md), ADR-0083–0085.
