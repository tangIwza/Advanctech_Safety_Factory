# Frontend, persistence, and access architecture

Inspected live GitHub `main` at `06d9c46599de696cd88876fea0befb0248d2de2c` and compared it with `codex/cctv-fire-ppe-forklift` at `a1747b4eebcfc39f060cc444719894915e82ecc8` on 10 December 2026. The local checkout matches the latter commit. GitHub reports main five commits ahead and zero behind. `codex/mac-monitoring-demo` points to the same commit as main according to the root analysis branch inventory.

## Architecture finding

AiCS is a React single-page application backed by a shared FastAPI monitoring process. It uses REST for operator commands and saved records, WebSocket JSON plus JPEG messages for live monitoring, and a separate WebSocket for manual ADAM output tests. Persistent records are in one SQLite database; uploaded videos and evidence images are filesystem objects. This is an edge/workstation application with shared monitoring state, rather than a distributed multi-tenant service.

## Frontend component structure on main

```text
main.tsx
└─ App.tsx — central orchestration and state
   └─ Layout — responsive navigation, theme, connection/model status
      ├─ Monitoring
      │  ├─ VideoCanvas — JPEG view plus canvas detection/zone overlay
      │  ├─ DrawingModeSelector
      │  ├─ SourcePanel — source, playlist, lifecycle commands, alarm mute
      │  ├─ ZoneList — rule occupancy/status and actions
      │  └─ AlertFeed — recent events, acknowledge, evidence
      ├─ Detection zones — source-specific saved configuration
      ├─ AlertHistory — filtered, paginated history and CSV export
      ├─ Model — model classes/device/checkpoint/training metadata
      ├─ AdamPanel — manual ADAM-6050 output testing
      └─ SettingsPanel — confidence/matching/resolution settings
   ├─ ZoneEditor — rule/geometry/calibration form
   ├─ ZoneCopyDialog — clone a zone to another video
   ├─ SnapshotDialog — authenticated evidence loading/download
   └─ Connection modal/toasts/browser sound
```

`App.tsx` owns React hook state directly: page, model metadata, settings, video library, active editing geometry, selected zone, alternate-source zones, modals, token, toasts and sound. There is no Redux store, query-cache library, or React Router dependency. Navigation uses the URL hash and browser history. Component-local state handles forms, source selection, history filters and manual hardware control.

At boot/reconnection, App loads `/api/classes`, `/api/videos`, and `/api/settings` concurrently. It merges PPE, vehicle and fire class metadata from the backend. It receives active-source zones/alerts/counts/detections through `useStream`; saved zones for another selected source are fetched with REST. Rule edits send `expected_version` for optimistic conflict detection. Browser theme is in localStorage; the operator token is in sessionStorage. Browser audio needs user activation.

Source evidence: main [App.tsx L28–160](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/App.tsx#L28-L160), [package.json](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/package.json), [api.ts L1–39](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/api.ts#L1-L39).

## Network contracts

| Channel | Purpose | Main behavior |
|---|---|---|
| REST `/api/classes`, `/api/settings`, `/api/videos` | Bootstrap/configuration/library | JSON; video upload uses multipart FormData |
| REST `/api/stream/*` | Start, IP camera, stop, pause, resume | Commands change the shared monitor |
| REST `/api/zones` and `/api/zones/{id}` | Source-specific rule CRUD | Normalized geometry, backend validation, optional expected version |
| REST `/api/alerts*` | Historical events, acknowledge, evidence, CSV | Authenticated image/CSV fetched as blobs |
| WS `/ws/stream` | Live state and images | JSON metadata followed by binary JPEG; heartbeat when unchanged |
| REST `/api/adam/alarm` | Audible alarm mute | SourcePanel polls every 5 s and sends PUT for mute state |
| WS `/ws/adam` | Manual output testing | Separate connection and commands; 5 s client ping |

`useStream` pairs each binary Blob with the immediately preceding frame packet. An image becomes visible only if its sequence is still the newest and its socket generation is current. Old image URLs are revoked. This prevents a delayed image decode or stale reconnect from painting an old frame with newer metadata. The video overlay reads `frame.packet`, so annotations correspond to the displayed JPEG. Transient disconnects use exponential retry (1 s through 15 s); auth/origin close codes 4401/4403 stop retry and request connection settings. Initial events seed an ID set without replaying sound/toasts; subsequent unseen IDs trigger notifications. The set is compacted after 10,000 IDs.

Source evidence: [useStream.ts L16–80](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/useStream.ts#L16-L80), [VideoCanvas.tsx L51–138](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/components/VideoCanvas.tsx#L51-L138), [SourcePanel.tsx L21–60](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/components/SourcePanel.tsx#L21-L60), [AdamPanel.tsx L13–55](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/components/AdamPanel.tsx#L13-L55).

## Data model and persistence

| SQLite table | Stored content | Architectural role |
|---|---|---|
| `meta(key, value)` | Model class schema and monitor settings as JSON values | Rejects model class-order changes against existing stored zones; settings persistence |
| `zones(id, source_id, payload)` | Validated zone object as JSON | Source-specific rule configuration, version and timestamp; source index |
| `videos(id, name, filename, size, created_at)` | Uploaded-video metadata | Links library entries to uploaded files |
| `alerts(id, source_id, zone_id, created_at, payload, snapshot, acknowledged_at, resolved_at)` | Event metadata/payload and evidence filename | Filtered historical review, acknowledgement, resolution and snapshot retrieval |

Database location is `<data_dir>/safety.sqlite3`; default `<project>/backend/data`. Sibling folders `uploads/` and `snapshots/` contain media. The database uses WAL, parameterized SQL, a process-local reentrant lock, and short-lived connections with transaction commit/rollback. Zones and event payloads use JSON rather than normalized relational sub-tables. There are indexes on zone source and event time. SQL foreign keys are not declared; zone deletion retains historical alert payloads. Schema initialization sets user_version=1, with no migration framework in this file.

Zone updates increment version and reject a supplied stale expected version with a conflict. Omitting expected_version is permitted by the backend contract, although the UI supplies it. Snapshot lookup verifies the resolved file remains under the snapshots directory. Interrupted unresolved alerts are closed at startup with reason `monitoring_restarted`. Pruning removes events older than 30 days or beyond the newest 5,000 and removes unreferenced snapshot files. Uploaded videos are not pruned by this event-retention routine.

Source evidence: [store.py L20–64](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/store.py#L20-L64), [store.py L78–107](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/store.py#L78-L107), [store.py L118–178](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/store.py#L118-L178), [config.py L10–30](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/config.py#L10-L30).

## Validation and access boundary

Pydantic models reject extra properties and non-finite numeric values. Geometry uses coordinates 0–1; polygons require 3–64 vertices and geometric validation. A PPE zone must name at least one wearable class; other rule kinds cannot carry PPE requirements. Pathway speed limits require calibration. Main additionally validates zone color as a six-digit hexadecimal string, and accepts either one video ID or a playlist of 1–100 unique non-empty IDs. Enabled fire/vehicle rules check the corresponding model files are present before saving.

All `/api/` operations share an optional bearer token. Production configuration requires at least 32 URL-safe token characters. HTTP compares the token with `secrets.compare_digest`, validates explicit browser origins, and sets no-store for API responses, nosniff and same-origin referrer policy. `/ws/stream` carries the bearer credential as a WebSocket subprotocol, checks origin, and caps connected live stream clients at 16. Static UI and `/health` are outside `/api/` auth. This is one operator credential for the entire application; there are no user accounts, role-specific permissions, per-user audit actor fields, or tenant boundary in these inspected contracts.

Uploads have middleware and per-file byte limits (default 500 MB), allowed suffixes MP4/AVI/MOV, sanitized display filenames, generated storage names, and OpenCV decoding/dimension validation. Snapshot paths and frontend static-file paths are constrained to their intended directories. CORS is explicitly configured and wildcards are rejected.

Source evidence: [schemas.py L13–132](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/schemas.py#L13-L132), [main.py L90–105](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/main.py#L90-L105), [main.py L162–201](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/main.py#L162-L201), [main.py L309–353](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/main.py#L309-L353), [config.py L42–62](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/backend/config.py#L42-L62).

## Main changes beyond the CCTV branch

| Capability | CCTV branch `a1747b4` | main / mac demo `06d9c46` |
|---|---|---|
| Operator pages | monitor, zones, alerts, model, settings | Adds ADAM page |
| Video playback | Single video with loop option | Ordered multi-video playlist, loop playlist, current index in packet |
| Zone creation | Draw rectangle or polygon | Adds full-frame geometry shortcut |
| Zone reuse | Manual recreation | Copy a separate zone to another video, disabled by default |
| Zone styling | Rule-kind color | Optional persisted custom zone color; violations still red |
| Hardware UI | No ADAM controls | ADAM-6050 manual output testing; source-panel audible-alarm mute |

Copying a zone copies geometry, rule and calibration into a new POST `/api/zones` request; it is not a linked template or server-side copy API. The UI warns that geometry/calibration must be checked for the destination camera view. ADAM connection is explicitly initiated by the operator and does not auto-reconnect in AdamPanel. Its close-state messages distinguish output-state schema mismatch and another controlling panel (4409).

Source evidence: [compare](https://github.com/tangIwza/Advanctech_Safety_Factory/compare/a1747b4eebcfc39f060cc444719894915e82ecc8...06d9c46599de696cd88876fea0befb0248d2de2c), [ZoneCopyDialog.tsx L10–41](https://github.com/tangIwza/Advanctech_Safety_Factory/blob/06d9c46599de696cd88876fea0befb0248d2de2c/frontend/src/components/ZoneCopyDialog.tsx#L10-L41).

## Deployment implications and suggested future architecture

Current deployment serves built `frontend/dist` from FastAPI on port 8000. Development uses Vite on 5173 with `/api`, `/health` and `/ws` proxies to FastAPI. `run_backend.bat` selects the project virtual environment, binds loopback and sets one Uvicorn worker. This matches shared in-memory monitoring state and process-local database locking. Sixteen live viewers are not sixteen independent camera pipelines; multiple browser tabs operate the same monitor.

For future multi-camera or multi-site operation, introduce camera/session identifiers, a registry of independent capture/inference workers, scoped live subscriptions, and resource scheduling. For organizational deployment, add user identity/roles and attributable audit events. For larger retention or server operation, use managed object storage and a database with migrations and atomic optimistic updates. Split App orchestration into domain hooks and generate TypeScript API contracts from the Pydantic/OpenAPI schema when frontend/backend evolution increases. These are recommendations, not implemented features.

## Suggested slide copy

**Software architecture:** “React operator interface communicates with one FastAPI application through REST commands and WebSocket live updates. The monitoring engine combines AI detections with configurable zone rules, persists events in SQLite, and presents snapshots, acknowledgements and CSV history.”

**Data architecture:** “SQLite stores source-specific zones, monitoring settings, video metadata and alert lifecycle records. Uploaded videos and JPEG evidence are stored locally. Versioned zone updates protect against conflicting operator edits.”

**Main-branch additions:** “The current main branch adds video playlists, reusable zone copies, custom zone colors, full-frame rules and ADAM-6050 hardware controls.”

**Scope/limitations:** “The current design has one shared monitoring session and one operator credential. Multi-camera scheduling, user roles and distributed storage are future extensions.”

This review is static source analysis; no hardware, camera, performance, or new deployment validation was performed by this subtask.
