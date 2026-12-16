# Addendum A1 rev2: Two-channel split (factory Mode B channel + owned channel)

**Status:** design only. Nothing has been built or run. The only measurement is one read-only (mode=ro) read of the live database in this pass. This addendum adds to the approved design (crucial-project-collab-design.md) and replaces these parts of it: decision 3's "They share the factory's daily cap" (:9), guardrail 2's "Owned uploads count against the same daily cap" (:180), the shared-cap risk (:279) and P4 gate (a) (:251).
**Lands as:** a new **P3b**, after P1. It can run alongside P2 and P3 and must be finished before P4.
**Review IDs:** R1.n is reviewer 1 item n (16 items). R2.n is reviewer 2 item n (12 items).

## Changes from rev1
1. Startup never raises. Schema and config checks run at construction and set a degraded code. Bindings load lazily, on first use, and a failure becomes `AUTH_UNAVAILABLE` with a retry (R1.1, R2.10).
2. Identity breakers and M4 pause rows are latched (`cooldown_until` NULL). The code that reads them is now named, and a trip poisons the cached binding (R1.2, R2.3).
3. After a wrong-channel upload, the video is made private and its publishAt is removed. It is not deleted (R2.3).
4. A missing `snippet.channelId` in the insert response counts as `WRONG_CHANNEL_UPLOADED` (R1.3).
5. Pins and project keys move from YAML into a new DB table, `publisher_registry`. Only a CLI writes them, after code checks (R2.1, R2.4).
6. Pin order is enforced in code: no other profile can be bootstrapped or pinned while the hunter profile is unpinned (R2.1).
7. The factory pin is checked against the legacy uploads with one `videos.list` call for all of them (1 unit). This answers Q5 (R2.1).
8. `cloud_project_label` is dropped. The real project number comes from the credentials' `client_id`, and the registry keeps it UNIQUE per profile. The ledger is keyed by profile (R1.4, R2.5).
9. Renaming a profile or a breaker in config halts with `HALTED_PROFILE_CONFIG` (registry mismatch) instead of silently resetting safety state (R2.4).
10. `bootstrap-auth` now checks before it commits. The new consent stays in memory and is checked; only then is the old token backed up and replaced. It also passes `prompt="select_account consent"` (R1.5, R2.2).
11. The vault no longer creates its directory unless `create=True`, and only bootstrap passes that. A per-process tmp name is now mandatory (R1.6, R1.14, R2.10).
12. Uploads first claim their row (`UPLOADING`, `claim_owner`) in BEGIN IMMEDIATE. The update after the insert is guarded. A stale claim halts its profile, and a new reconcile CLI clears it (R2.6).
13. Outbox creation never resets a row that has left `OUTBOX_READY`. This follows from change 12 and store.py:985.
14. Before any spend, the video path must stay inside the bundle, and its recomputed sha256 must equal the bundle's hash and the hash in the DB artifacts row (R2.7a).
15. Owned routing requires the M2 provenance marker, and intake-owned refuses exact copies of Mode B media (R1.9, R2.7b/c).
16. Each profile's copyright breaker counts that profile's own hazard statuses. The owned breaker can now trip and publish-owned checks it (R1.8, R2.8).
17. The daemon returns `HALTED_PUBLISHER_UNVERIFIED` before any acquisition when the factory binding is not verified (R2.9).
18. Quota `spend` becomes one conditional upsert statement (R2.11).
19. The config model is strict: unknown keys are refused, lanes must be valid RightsMode values, and only the hunter may have an API key. Forced-private always means no publishAt. `route()` raises on an unmapped mode, a null category refuses the upload, and the config path is anchored to PROJECT_ROOT (R1.10, R2.12).
20. The claim that forHandle use shows in the ledger and status is dropped. Test spies enforce it instead (R1.7).
21. §9 is corrected: `publications` keeps its PK (R1.11).
22. The new index and the registry table are created in `initialize()` for v1 databases, so fresh and migrated v1 databases match (R1.12).
23. `telemetry_ledger` is out of scope, with a precondition. The packaging rescue uses the binding of the row's own profile (R1.13).
24. Gates that run on a copy still spend real quota. Those units are logged and the undercount is accepted. Reference numbers were re-read and marked stale (R1.15).
25. Citations fixed: `:662`; the 7 `remote_video_id` rows are the upload evidence; the guard uses `part="id,snippet,contentDetails"`; two tests that need no change are dropped from the update list (R1.16).
26. The test list is rebuilt around real fixture rows (R1.3).

## 0. Naming (avoid three existing meanings of "profile")
- `jobs.profile` is the content profile (store.py:36).
- `_channel_profile_map` maps source channels to niches (daemon.py:153-162).
- New name: **publisher profile**. It appears as:
  - the config file `config/publisher_profiles.yaml`;
  - the DB column `publisher_profile`;
  - the DB table `publisher_registry`;
  - the CLI flag `--publisher-profile`.
- Code never contains a profile name as a literal. It finds a profile by its lane (`route()`) or by the `hunter: true` flag.

## 1. Publisher profile (data, no secrets, no identities)
```yaml
schema_version: apex.publisher_profiles.v1
profiles:
  factory:
    platform: youtube
    lanes: [MODE_B_TRANSFORMATIVE]
    vault_dir: "%LOCALAPPDATA%\\clippipe\\auth"      # existing dir (vault.py:12); nothing moves
    display_handle: "@xellxz1"                       # replaces literal at cockpit.py:298
    has_api_key: true
    hunter: true                                     # sole key/project the hunter may use
    daily_cap: {source: graduation}                  # L10 ramp, store.py:786-843
    graduation: L10_RAMP
    privacy: {mode: graduation, allow_publish_at: true, notify_subscribers: false}
    on_soak_hazard: DELETE_AND_STRIKE_SOURCE         # today: youtube_adapter.py:470-474
    licensed_content_is_hazard: true                 # today: is_mode_b=True, :471
    breakers:
      copyright: {name: COPYRIGHT_STRIKE_BREAKER, hazard_statuses: [STAGING_ABORTED_CLAIM],
                  window_days: 7, threshold: 2, cooldown_minutes: 1440}   # today's values, gc_and_breakers.py:92-110
      identity: PUBLISHER_IDENTITY_FACTORY           # latched
    auth_retry_sec: 900                              # proposed (= radar_interval_sec, daemon.py:87); Q6
    telemetry: {enabled: true, bandit_feedback: true, limit: 15}
    funnel: {offers_path: config/affiliate_offers.yaml}
    category_id: {source: niche_map}                 # daemon.py:70-75
  owned:
    platform: youtube
    lanes: [MODE_A_OWNED]
    vault_dir: "%LOCALAPPDATA%\\clippipe\\auth_owned"
    display_handle: null
    has_api_key: false
    hunter: false
    daily_cap: {source: fixed, value: 1}             # Q1
    graduation: NONE
    privacy: {mode: forced, value: private, allow_publish_at: false, notify_subscribers: false}
    on_soak_hazard: REPORT_ONLY                      # Q2
    licensed_content_is_hazard: false
    breakers:
      copyright: {name: COPYRIGHT_STRIKE_BREAKER_OWNED, hazard_statuses: [STAGED_HAZARD],
                  window_days: 7, threshold: 2, cooldown_minutes: null}  # latched; Q2
      identity: PUBLISHER_IDENTITY_OWNED
    auth_retry_sec: 900
    telemetry: {enabled: true, bandit_feedback: false, limit: 15}
    funnel: {offers_path: null}                      # Q3: no footer until decided
    category_id: {source: fixed, value: null}        # null refuses publish; operator sets before P4
```
Pinned channel ids and project keys are **not** in YAML. They live in `publisher_registry` (§2, §5).

**Validator, static part.** It runs at load as a pydantic model with `extra="forbid"`. Lanes are typed `RightsMode` (contracts.py:18), and enums are strict. It fails closed: no binding is built, publishing refuses, and the production cycle returns `HALTED_PROFILE_CONFIG`. Rules:
- Each RightsMode appears in at most one profile's `lanes`.
- `vault_dir`, after env expansion, resolved and case-folded, is unique across profiles.
- Exactly one profile has `hunter: true`. Its lanes include MODE_B_TRANSFORMATIVE.
- `has_api_key: true` only when `hunter: true` (R1.10).
- `privacy.mode: forced` with private requires `allow_publish_at: false`, whatever the graduation setting. `graduation: NONE` requires forced private (R1.10).
- Copyright and identity breaker names are unique across profiles.

**Validator, DB part.** It runs at daemon construction and at every CLI start. It reads only and never raises; a failure sets `HALTED_PROFILE_CONFIG`.
- On a v1 database, the set of configured profiles must equal the set of `publisher_registry` rows.
- For each profile, `lanes` and both breaker names must equal the registry row.
- Every distinct `publisher_profile` in `publications` and `publisher_graduation_state` must be a registry row.
- A rename therefore halts instead of silently starting a fresh cap, a fresh graduation row (store.py:759-768) or an unread OPEN breaker (R2.4).

**`DaemonConfig.publisher_profiles_path`** defaults to `PROJECT_ROOT / "config" / "publisher_profiles.yaml"`, anchored like seeds_path (daemon.py:101; seeds.py:20). It must be a DaemonConfig default: fleet/unified_daemon.py:422 sets only `dashboard_port` and `loop_sleep_sec`, so a CLI-only flag never reaches the 24x7 daemon (R2.12).

## 2. Fail-closed wrong-channel guard
**Scopes: no re-consent; the existing token is unchanged.**
- `channels.list` accepts `youtube.force-ssl` (youtube.v3.json:788-794), and `mine` returns the authenticated user's channel (:756-760).
- The locked scopes request force-ssl (youtube_adapter.py:27-30).
- force-ssl is the only Data API scope ever requested. Seven uploads exist: 7 `publications` rows have `remote_video_id` set (mode=ro, this pass). Ledger units are not evidence of success, because the spend runs before the file check and before the insert (youtube_adapter.py:295-299) (R1.16).
- videos.insert accepts force-ssl (youtube.v3.json:3814-3819). That force-ssl was granted is an inference; the stored grant was not measured.

**Mechanism: `PublisherBinding(profile)` is the only object that hands out OAuth credentials.** It is built lazily, on first use, and never in `AutonomousDaemon.__init__` or `bootstrap()`. Today bootstrap makes no OAuth call (daemon.py:201-221). It can make network calls through `resolve_seed_channel_ids`, but those errors are caught per row (:266-269).
- **States:** `VERIFIED`, `UNPINNED`, `AUTH_UNAVAILABLE(retry_at)`, `BLOCKED` (identity breaker OPEN) and `POISONED`.
- **Errors:** every exception during the build maps to a state. Nothing propagates.

1. If `breakers.identity` is OPEN, the binding is `BLOCKED`. Do not load anything.
2. If `vault_dir` does not exist, the binding is `AUTH_UNAVAILABLE`. It never creates the directory (R1.6).
   - `vault = DPAPISecretVault(vault_dir)`: the vault constructor no longer mkdirs (§9).
   - `creds = _load_or_refresh_credentials(vault)` (youtube_adapter.py:64-82).
   - A RefreshError, a network error or a missing token gives `AUTH_UNAVAILABLE`, retried after `auth_retry_sec`.
3. If `creds.granted_scopes` is known and lacks force-ssl, refuse with `SCOPE_MISSING`.
   - granted_scopes is filled at consent (google_auth_oauthlib/helpers.py:148) and on refresh (credentials.py:454-457).
   - `to_json` does not persist it (:560-570), so it is often None. None means unknown, not a failure.
4. **Project key** (R1.4, R2.5): the numeric prefix of `creds.client_id`, matching `^(\d+)-` (client_id at credentials.py:249-251, :564). Never log the client_id.
   - Unparsable gives `PROJECT_UNRESOLVED`. The format is not measured on these files; the P3b.2 gate measures it.
   - It must equal `publisher_registry.project_key` when that is set.
   - It must differ from every other profile's project key.
5. If `publisher_registry.channel_id` is NULL, the binding is `UNPINNED`. Verify and bootstrap may run; every write is refused.
6. Spend `quota[profile].spend("channels.list", 1)`: 1 shared_pool unit on that profile's ledger (quota.py:27).
7. Call `channels().list(part="id,snippet,contentDetails", mine=True)`. It is still 1 unit, and it also returns the title and the uploads playlist id (R1.16).
   - Require exactly one item, with id equal to the registry `channel_id`.
   - On a mismatch or zero items, raise `WrongChannelError(seen, expected)`, trip `breakers.identity` latched, mark the binding `POISONED`, and log.
   - Before this check, no `videos.insert` spend or call has happened.
8. **Cache.** The verified id and the uploads playlist id are held in memory with the Credentials object and are never written to disk. The profile's Data API client and Analytics client share that one object, so telemetry is guarded too. Today each adapter loads separately (:249, :574).
   - Refreshes inside the process keep the same refresh token.
   - **Invalidation:** any token change on disk takes effect only through a new binding, and every build re-verifies. A trip drops the cached binding. A new binding is built only once the breaker is CLOSED, which only the operator can do (§4).
   - **Cost:** 1 unit per build: once per profile per daemon process, once per CLI run, and once per retry after `AUTH_UNAVAILABLE`.
9. **Post-upload check, no API cost.** Read `snippet.channelId` from the insert response (VideoSnippet.channelId, youtube.v3.json:12232-12243) and store it as `remote_channel_id`.
   - Missing or different: set the row to `WRONG_CHANNEL_UPLOADED`, latch `breakers.identity`, and poison the binding (R1.3).
   - **Disarm** (R2.3): if the upload was not private, or carried a publishAt (factory graduated stage, youtube_adapter.py:268-276; 2 of the 7 live rows are private with publishAt, mode=ro), call `videos.update(part="status")` once. The body is `{privacyStatus: private, selfDeclaredMadeForKids, containsSyntheticMedia}` from the bundle, with no publishAt. That costs 50 shared_pool units (quota.py:30).
   - This disarm is the only write a poisoned binding may make. Never delete.
10. **Test fakes go through the guard too.** They must answer `channels().list` and return `snippet.channelId` on insert.

**Pinning: the CLI checks before it commits** (R2.1, R2.2; this merges the pin-order fix and the token-overwrite fix).
- `publisher-verify --publisher-profile P [--pin <id read in Studio>]` builds the binding without consent. It prints `{channel_id, channel_title, project_key, matches_pin}`. With `--pin` on an unpinned profile:
  - The typed id must equal the seen id, or the command exits 4.
  - **Hunter profile:** one `videos.list(part="snippet", id=<every remote_video_id attributed to P with remote_channel_id NULL, ≤50 per call>)`, 1 unit (quota.py:26; spent per call, youtube_adapter.py:384). It requires at least 1 item, and every returned `snippet.channelId` must equal the seen id. Ids that are not returned are reported and keep NULL.
  - **Any other profile:** it refuses unless the hunter is pinned. The seen id must differ from every other pin and from every `remote_channel_id` on another profile's rows.
  - On success, one transaction writes the registry `channel_id`, `project_key` and `pinned_at`, plus `remote_channel_id` on the returned legacy rows.
- `bootstrap-auth --publisher-profile P [--force-consent] [--expect-channel <id read in Studio>]`:
  - Refuse with 0 API calls if P is not the hunter and the hunter is unpinned.
  - This is the only command that may create `vault_dir`.
  - With an existing token and no `--force-consent`, it skips consent and verifies, as above.
  - Otherwise it consents with `flow.run_local_server(port=0, prompt="select_account consent")`. The kwargs reach `authorization_url` (flow.py:375-388, :456); today only `access_type=offline` is set (:243). The **new credentials stay in memory**. Today :90-92 stores them before any check.
  - Required checks on the new credentials:
    - `refresh_token` is not None;
    - force-ssl is granted when known;
    - the project key passes step 4;
    - `channels.list(mine)` (1 unit) equals the registry pin when P is pinned. When unpinned, it equals `--expect-channel` (required then) and passes the cross-profile checks above.
  - Only then:
    - copy the existing `youtube_token.dpapi` to `youtube_token.dpapi.bak-<UTC timestamp>` in the same directory (it stays DPAPI-encrypted);
    - replace the token atomically;
    - when P was unpinned, write the registry pin and project key in one transaction.
  - On any failure: discard the new credentials, leave the old token untouched, print `{seen_channel_id, seen_title, reason}` and exit non-zero.

If a later refresh reports force-ssl missing, run `bootstrap-auth --publisher-profile factory --force-consent`. A wrong pick can no longer destroy the only working factory token.

## 3. Lane-to-profile routing (enforced from DB provenance, not from a flag)
- **Source of truth:** `edit_plans.edl_json.rights_mode` for `publications.edit_plan_id` (contracts.py:189). ReleaseReceipt has no rights_mode (release_gate.py:120-126), so do not read it from the bundle.
- **`route(plan, job_id)`:**
  - **MODE_B_TRANSFORMATIVE** routes to the hunter's lane profile. The daemon hard-codes MODE_B (daemon.py:513, :541).
  - **MODE_A_OWNED** routes to the owned profile **only if** two things hold (R1.9, R2.7c):
    - the job has an M2 provenance artifact (kind `owned_provenance`, with sha256) that only intake-owned writes;
    - every origin in it is on the allowlist. The only voice origin is KOKORO_82M (operator decision: published voice is Kokoro only; collab design :10).
  - The marker matters because `rights_mode` can be set without provenance: board.py:518 takes `rights_mode or profile.default_rights_mode`, service.py:578 accepts a rights_mode, and seeds may declare one (hunter/seeds.py:55, :64).
  - An unmapped or ambiguous mode, or a missing marker, raises `PublisherRoutingError` (R2.12).
- **At outbox creation:**
  - `create_publication_outbox` (store.py:972-990) takes a required `publisher_profile = route(...)`. Update service.py:968-973 and intake-owned (M1 step 7) to pass it.
  - Replace `INSERT OR REPLACE` (:985) with `INSERT … ON CONFLICT(publication_id) DO UPDATE … WHERE status='OUTBOX_READY' AND publisher_profile=excluded.publisher_profile`, and refuse when rowcount is 0.
  - Why: bundle ids are deterministic (`pub_{job_id}_{idx}`, service.py:935). A REPLACE on an uploaded row would wipe its remote ids and claim, and CASCADE-delete its analytics (store.py:217, :234).
- **At publish:** the adapter is bound to profile P. `upload_bundle` refuses before any spend, in this order:
  1. **Routing** (`PublisherRoutingError`): `row.publisher_profile` is NOT NULL and equals P; `route(plan, job) == P`; `bundle.edit_plan_id == row.edit_plan_id`; `bundle.platform == row.platform`.
  2. **Privacy:** when `privacy.mode` is forced, `privacy_status` must equal the forced value and `publish_at_iso` must be None. `resolve_upload_privacy` (:263-277) is never called. A None privacy on a forced profile is refused; today it falls into the graduation ramp (:290-291).
  3. **Category:** the value comes from the profile. Null refuses. The `"24"` defaults at youtube_adapter.py:288 and daemon.py:563 are removed (R2.12).
  4. **Media** (`MEDIA_MISMATCH`, R2.7a):
     - resolve `bundle_root / bundle.video_path` and require it to be inside `bundle_root` (`video_path` is an unchecked str, contracts.py:274);
     - the recomputed sha256 must equal `bundle.video_sha256` (:275);
     - it must also equal the job's export artifact row in `artifacts.sha256`. The factory writes it at service.py:964 via :1004-1012; intake-owned registers the same kind of row.
  5. **Guard:** the binding is VERIFIED (§2).
  6. **Claim** (R2.6). In one `BEGIN IMMEDIATE`:
     - identity and copyright breakers for P are closed;
     - the profile's cap rule holds, counting `UPLOADING` and uploaded rows (§4);
     - run `UPDATE publications SET status='UPLOADING', uploaded_at=?, claim_owner=? WHERE publication_id=? AND status='OUTBOX_READY' AND publisher_profile=?` and require rowcount 1.
  7. **Spend:** `spend("videos.insert")`, then the insert.
     - Any exception before the first `next_chunk()` releases the claim (status back to `OUTBOX_READY`, `uploaded_at` NULL).
     - Any exception after it keeps `UPLOADING`.
  8. **Final UPDATE:** sets `remote_video_id`, `remote_channel_id`, status, privacy and publishAt, with `WHERE publication_id=? AND status='UPLOADING' AND claim_owner=?`. Rowcount must be 1, or record an incident. This replaces today's `WHERE bundle_id=? AND platform=?` with an unchecked rowcount (:356-373).

  Today the spend at :295 runs before the file check at :297-299.
- **`UPLOADING` rows:**
  - They count toward the cap and are never retried automatically.
  - A claim older than `upload_claim_stale_min` (Q6) halts that profile with `HALTED_UNRECONCILED_UPLOAD`.
  - `runner reconcile-uploading --publisher-profile P` lists the channel's recent uploads with `playlistItems.list` on the cached uploads playlist (1 unit, quota.py:28). The operator then attaches the remote id or marks the row `FAILED_RECONCILED`.
- **Other writes** (`apply_thumbnail`, `abort_staged_publication`, `rotate_packaging`, `upload_caption_track`, `finalize_clean_soak`; :410-557):
  - They look up the row by `remote_video_id` and require `row.publisher_profile == P`.
  - They require a closed identity breaker. The §2 disarm is the only exception.

## 4. Per-profile caps, graduation, quota, breakers, analytics, funnel, status
- **Degraded start** (R1.1, R2.10). At construction, without raising, read `PRAGMA user_version` and run both validator parts.
  - On v0 the code is `HALTED_SCHEMA_NOT_MIGRATED`; on a config failure it is `HALTED_PROFILE_CONFIG`.
  - When degraded: `bootstrap()` skips the graduation read (daemon.py:210) and handle resolution (:208); the radar does Atom polling only, with no quota spend (:306-317); telemetry is skipped; status reports the code; the production cycle returns the code.
  - Without this, `--once` raises in bootstrap (runner.py:107-109). In the 24x7 process, one shared try (unified_daemon.py:420-429) would also leave `fleet_orch` None and stop the 7 rigs (:435).
- **Production pre-check** (R2.9). Run it after the copyright and M4 checks (daemon.py:445-447) and before the cap and candidate pick (:457-472):
  - factory identity breaker OPEN, or factory binding not `VERIFIED` (built lazily here): return `HALTED_PUBLISHER_UNVERIFIED`;
  - a stale `UPLOADING` claim: return `HALTED_UNRECONCILED_UPLOAD`.
  - Without this, each tick downloads (:509-515) and renders (:537) and refuses only at upload (:564).
- **Cap:**
  - `count_publications_since(platform, publisher_profile, hours)` counts rows with `remote_video_id IS NOT NULL OR status='UPLOADING'`, minus aborted and failed rows, by `COALESCE(uploaded_at, created_at)`. Today it counts only `remote_video_id NOT NULL` by `created_at` (store.py:845-859).
  - The factory rule stays at daemon.py:457-468 (graduation cap outside burn-in), with the profile from the hunter lane. The claim (§3) enforces the same rule.
  - publish-owned enforces the owned `daily_cap` through the claim, before any API call.
  - `list_reserved_publish_slots` (store.py:861-875) becomes per profile.
- **Graduation:**
  - The key is `(platform, publisher_profile)`.
  - `record_burn_in_outcome` (youtube_adapter.py:457, :504) runs only for `L10_RAMP` profiles.
  - `get_graduation_state` may auto-insert (store.py:759-768) only for an L10_RAMP profile that is in the registry.
  - `select_next_niche` and bootstrap (daemon.py:210, :335) use the hunter key.
  - `finalize_clean_soak`'s `is_mode_b` (:467, :471) is replaced by `licensed_content_is_hazard` and `on_soak_hazard`. Owned `REPORT_ONLY` marks the row `STAGED_HAZARD` and keeps the video private: no delete, no source strike.
- **Quota:**
  - `QuotaGovernor(store, publisher_profile=P, bucket_caps=…)`. The profile is required; today there is none (quota.py:48-57).
  - The ledger key is `(quota_date_pt, publisher_profile, bucket)`. The registry's UNIQUE `project_key` makes profile and real project 1:1. It is keyed by profile, not by project number, because the radar spends with the API key before any OAuth load (daemon.py:306-312).
  - `spend` becomes one statement (R2.11): `INSERT … ON CONFLICT(…) DO UPDATE SET units_used = api_quota_ledger.units_used + excluded.units_used … WHERE api_quota_ledger.units_used + excluded.units_used <= :cap`. Rowcount 0 raises `QuotaExceededError`. Check `needed <= cap` before the insert.
    - Today it reads outside a write transaction and writes an absolute value (quota.py:88-107). `_connect` uses the default deferred mode (store.py:304-309).
  - `snapshot_today` reports per profile, with that profile's registry `project_key`.
  - Analytics calls stay unmetered (youtube_adapter.py:565-576). Do not invent a cap.
- **Breakers:**
  - `evaluate_copyright_breaker(profile)` counts `WHERE publisher_profile = ? AND status IN (hazard_statuses) AND updated_at >= cutoff`. It trips that profile's breaker with that profile's `cooldown_minutes`.
    - Today it counts only `STAGING_ABORTED_CLAIM` (gc_and_breakers.py:100). The owned profile never writes that status, so without this its breaker could never trip (R1.8, R2.8).
    - The factory keeps its name and values, so the live OPEN row keeps its meaning.
  - `trip(..., cooldown_minutes=None)` writes `cooldown_until` NULL. `is_open` resets only when `cooldown_until` is set (:82-84), so a NULL row stays OPEN until reset. Today `trip` always sets an expiry (:36-39).
  - Identity breakers, the owned copyright breaker and the M4 pause rows are always written latched (R1.2, R2.3).
  - **Who reads the identity breaker:** binding build, production pre-check, the claim, other writes, publish-owned, and that profile's telemetry pass.
  - **Who reads the owned copyright breaker:** the claim and publish-owned.
  - **Reset:** only the operator, with `runner breaker-reset --name <breaker>`, which calls `SafetyCircuitBreakers.reset`.
  - M4: `OPERATOR_PAUSE_ALL_PUBLISHING` gates both profiles. `OPERATOR_PAUSE_THIRD_PARTY` gates profiles whose lanes include MODE_B.
- **Analytics:**
  - One telemetry pass per profile, built from that profile's binding.
  - Selection (daemon.py:609-627) adds `AND p.publisher_profile = ?` with its own LIMIT, and uses `COALESCE(uploaded_at, created_at)` for the cutoff and the start date.
  - Bandit updates (:706-709) run only when `bandit_feedback` is true. That removes the gta6 defaults at :657 and :662 for owned rows (R1.16).
  - If a binding is not `VERIFIED`, its rows are skipped with `AUTH_UNAVAILABLE`. Nothing falls back to another profile.
  - The packaging rescue (:713-727, off by default, :99) uses the binding and category source of the pass's own profile. `NICHE_YOUTUBE_CATEGORY` applies only to `category_id.source: niche_map` (R1.13).
- **Funnel:**
  - `offers_path` comes from the profile. Null means no footer, and enrichment is skipped.
  - The factory's footer and handle line (youtube_adapter.py:139, :153, :205-207) are unchanged.
- **Status (M7):** `build_status_snapshot` (dashboard.py:23-85) returns `publisher_profiles: [{name, lanes, channel_id, project_key (registry), auth_status, identity_breaker, cap or graduation, uploads_24h, uploading, quota_today_pt}]` plus any degraded code.
  - Status never builds a binding or calls the network.
  - Because the vault no longer mkdirs by default, `auth_status()` (vault.py:122-129) does not create `auth_owned`.
  - The cockpit header and recent publications (cockpit.py:80-90, :298) show the profile and `display_handle`.
- **Out of scope:** `video_factory/ops/telemetry_ledger.py` is mode `"off"` (config/editorial_policy.yaml:22). Before that mode changes, its selection (:228-230) and its evidence cap (:13, :415-446) must take a `publisher_profile` scope (R1.13).

## 5. Schema v1 and migration (operator-run CLI, never in `initialize()`)
**Why a CLI:** there is no migration mechanism today (user_version 0, mode=ro this pass). Every process that builds a store, including the cockpit on every GET, re-runs SCHEMA_SQL (store.py:299-316; cockpit.py:108). An index on a new column inside SCHEMA_SQL would crash all of them on the old database.

**DDL deltas:**
- `publications`:
  - ADD COLUMN `publisher_profile TEXT` (nullable; NULL is refused at publish), `remote_channel_id TEXT`, `uploaded_at TEXT`, `claim_owner TEXT`.
  - The PK stays `publication_id` (store.py:197). Analytics_snapshots and retention_curves CASCADE from it (:217, :234); they are the only FK referrers (mode=ro).
  - Index `(publisher_profile, platform, uploaded_at)`.
- `publisher_graduation_state`: rebuild with PK `(platform, publisher_profile)`.
- `api_quota_ledger`: rebuild with PK `(quota_date_pt, publisher_profile, bucket)`.
- New table `publisher_registry`: `profile` PK, `lanes_json` NOT NULL, `copyright_breaker` NOT NULL UNIQUE, `identity_breaker` NOT NULL UNIQUE, `project_key` UNIQUE, `channel_id` UNIQUE, `pinned_at`, `updated_at`.
- A rebuild is needed because SQLite cannot alter a PK, and the old PKs would forbid a second profile. No FK references either rebuilt table.
- No change to circuit_breakers, bandit_arms, analytics_snapshots, retention_curves or any other table.
- `SCHEMA_SQL` carries the v1 table shapes for fresh databases. `initialize()` sets user_version=1 only when it created `publications`.
- v1-only objects (the registry table and the index) are created with IF NOT EXISTS in `initialize()` only when user_version ≥ 1. A fresh v1 database therefore matches a migrated one, and a v0 database is never touched (R1.12).
- On v0, new code degrades (§4).

**Attribution rule (no IDs named):**
- Each legacy publication goes to `route(plan, job)`.
- Abort the whole migration if any row has no plan or an unparsable EDL, or if it routes to a profile other than the one whose `vault_dir` is the pre-split vault. That vault is the only one that ever uploaded (daemon.py:172, runner.py:60).
- The graduation row and all ledger rows go to that profile. The unexplained search_list unit is included.
- Insert one registry row per configured profile, with `project_key` and `channel_id` NULL. Pins come later, from `publisher-verify --pin`.

**Command:**
```
python -m video_factory.ops.runner --db <path> migrate --to 1 [--dry-run]
```
- It takes BEGIN EXCLUSIVE.
- It refuses unless user_version is 0 and the static validator passes.
- It prints JSON with before and after values.
- It commits only when every in-transaction check matches; otherwise it rolls back and exits 1.

**Gate, on a copy taken with the daemon stopped (D5):**
- Read each value from that copy immediately before migrating.
- Reference values only, already stale (mode=ro, this pass; the radar keeps spending while production is paused, R1.15):
  - publications 7 (7 with `remote_video_id`, 7 MODE_B, 5 unlisted, 2 private with publishAt);
  - ledger 9 rows (videos_insert 7, shared_pool 457, batch_get_stats 162 — lane said 160, review said 161 — search_list 1);
  - graduation 1 row (ORGANIC_PUBLIC_RAMP / 7 / cap 2);
  - breakers 2 (COPYRIGHT_STRIKE_BREAKER OPEN until 2027-12-03; DISK_PRESSURE_RED CLOSED).
- After the migration:
  - counts and per-bucket sums are identical;
  - all 7 rows have `publisher_profile` = the hunter profile;
  - the registry has one row per profile, with NULL pins and keys;
  - the graduation row is field-identical apart from the new key;
  - `foreign_key_check` is empty, `quick_check` is ok, user_version is 1;
  - the index list equals a fresh `initialize()` database's list.
- A second run exits non-zero with no change.
- A forced failure leaves user_version 0 and counts unchanged. Measure this; do not assume the pragma is transactional.
- Old code against the v1 copy: `QuotaGovernor.spend` must fail before any HTTP call (an ON CONFLICT target mismatch is expected; measure it).

## 6. Onboarding the new channel (operator only; Claude never touches secret files)
Before you start, in the new Cloud project: enable YouTube Data API v3 and YouTube Analytics API, and check the consent-screen publishing status. Neither is measured here. Read the new channel's id in Studio. Pin the factory first (P3b.2); owned bootstrap refuses until you do.

PowerShell, as the operator:
```powershell
$owned = Join-Path $env:LOCALAPPDATA 'clippipe\auth_owned'
New-Item -ItemType Directory -Force $owned
Move-Item -LiteralPath "$env:USERPROFILE\Downloads\<exact downloaded client_secret file name>.json" -Destination $owned
& 'C:\lab\crucial project\.venv\Scripts\python.exe' -m video_factory.ops.runner --db '<copy or live db path>' bootstrap-auth --publisher-profile owned --expect-channel '<owned channel id from Studio>'
```
- **The client file is picked up** because the new directory holds no `client_secrets.dpapi`, so the newest `client_secret*.json` is migrated (vault.py:87-107). The plaintext copy stays, per operator decision 5.
- **The browser shows the account/channel chooser** because of `prompt="select_account consent"`. How it behaves for multi-channel accounts is not measured.
- **What bootstrap checks before writing anything** (§2):
  - a refresh token is present;
  - the scope is granted;
  - the project key is new: a factory client JSON dropped into `auth_owned` resolves to the factory project and is refused;
  - the seen id equals your `--expect-channel`, and it is neither the factory pin nor any factory upload's channel.
  - On a mismatch, nothing is stored; re-run it. It costs 1 unit on the owned ledger.
- **Never bootstrap the owned channel against the default vault.** `--publisher-profile` is required, the validator refuses duplicate `vault_dir` values, and the project-key check catches a wrong client file.
- **Pin the factory channel without re-consent:**
  ```
  ...runner --db <copy> publisher-verify --publisher-profile factory --pin '<factory channel id from Studio>'
  ```
  This costs 2 units on the factory ledger (`channels.list` and one `videos.list` over the legacy uploads). It pins only if your typed id, the token's channel and every returned legacy upload agree.

## 7. No quota sharding
- The hunter's API key and quota come only from the `hunter: true` binding, through `binding.api_key()`, which needs no OAuth verification. That covers forHandle (daemon.py:225, :241-245) and batchGetStats (:306-312). Any future search.list also goes through it.
- `api_key()` raises on a profile with `has_api_key: false`. `load_youtube_api_key` (vault.py:118-120) is never called on it.
- A missing key or `QuotaExceededError` ends the hunter step (as at :226-227 and :314-315). No code iterates over profiles.
- Status shows that the owned ledger never has `search_list` or `batch_get_stats` rows.
- forHandle spends `channels.list` into shared_pool (:241; quota.py:27), the same bucket the owned guard uses, so the ledger cannot reveal it. API-key spy tests enforce it (R1.7).

## 8. Phasing
Gates run on a DB copy plus a scratch jobs root. Every gate logs the real API units it spends, per profile. The live ledger is not corrected: the undercount is at most the logged units, against a shared_pool effective cap of 8,500 (10,000 × 0.85; quota.py:18, :53, :61) (R1.15).

| Step | Change | Gate |
|---|---|---|
| P0 add-on | No code. Take a mode=ro baseline of the §5 values on the stopped-daemon copy. The operator reads the factory channel id in Studio. | Values recorded with a timestamp. |
| P3b.1 | Strict profiles config and both validator parts; `publisher_registry`; schema v1; `migrate`; store APIs that take a profile; conditional-upsert `spend`; latched `trip`; degraded start (`HALTED_SCHEMA_NOT_MIGRATED`, `HALTED_PROFILE_CONFIG`); vault `create` flag and unique tmp name. | §5 gate. `daemon --once --dry-run --dashboard-port 0`: before (v0 copy, new code), exit 0, no traceback, production `HALTED_SCHEMA_NOT_MIGRATED`, 0 radar quota spends. After (v1 copy), the same action as old code on the v0 copy (today `HALTED_COPYRIGHT_BREAKER`, or the M4 halt after P1). A renamed-profile scratch config on the v1 copy gives `HALTED_PROFILE_CONFIG` with no traceback. Unit OK count not lower; replay 7/7. |
| P3b.2 | `PublisherBinding` (lazy, states) and guard; routing with provenance marker and media binding; upload claim; outbox no-reset; `publisher-verify [--pin]`; `bootstrap-auth --publisher-profile [--force-consent] [--expect-channel]`; post-upload check and disarm; `breaker-reset`; `reconcile-uploading`. | Fake-client tests (§10). Factory `publisher-verify --pin` on the copy: before, registry pin and project_key are NULL. After, the pin equals the Studio id, `project_key` parsed (format measured here), returned legacy rows n/7 all match and get `remote_channel_id`, shared_pool +2. Negatives on a scratch copy: a wrong typed id exits 4 (shared_pool +1, registry unchanged); owned bootstrap before the factory pin is refused with 0 API calls; a wrong registry pin gives `WrongChannelError`, the identity breaker OPEN with `cooldown_until` NULL, videos_insert unchanged. |
| P3b.3 | Per-profile daemon bindings (lazy); cap; graduation; telemetry; breakers with `hazard_statuses`; `HALTED_PUBLISHER_UNVERIFIED` pre-check; status; funnel; hunter pinned. | The dry-run tick matches the P3b.1 result. Ledger: hunter units only under the factory profile; the owned profile has 0 rows. Status JSON has 2 profile blocks; owned `auth_dir_exists` is false and no directory exists after the tick. On a scratch copy with the copyright breaker closed and the factory unpinned: `HALTED_PUBLISHER_UNVERIFIED`, 0 downloads, candidate status unchanged. Seeded scratch rows: an owned upload leaves the factory `uploads_24h` and graduation row unchanged. |
| P3b.4 | Operator onboarding (§6). The vault write is live; ledger and registry writes go to the copy. | Owned `auth_status`: before, all false (no directory); after, `has_client_secrets` and `has_oauth_token` true. Registry: owned pin equals the Studio id and differs from the factory pin; owned `project_key` differs from the factory's. Factory `publisher-verify` (no `--pin`) still returns the factory pin, so its token was not overwritten. Owned videos_insert 0. |
| Live cut-over | Hard-stop the daemon, take a snapshot, run `migrate` live, deploy, run `publisher-verify --pin` for factory (2 units) and owned (1 unit) on live, restart. | §5 numbers on live. Live pins equal the copy's pins. The first telemetry pass logs factory `VERIFIED` and owned `VERIFIED` or `AUTH_UNAVAILABLE`. No `WORKER_BOOTSTRAP_ERROR` in the unified daemon log. |
| P4 (amended) | publish-owned uses the owned binding. | (a) Owned videos_insert +1; factory unchanged. One new row with `publisher_profile` owned that went `UPLOADING` → `STAGED_*`, with `remote_channel_id` equal to the owned pin. `processing_status` NOT NULL needs a new write in `finalize_clean_soak`; today nothing writes it (:383-408, :495-502). (b) Each of these makes 0 `videos.insert` calls: a Mode B bundle; MODE_A_OWNED without the provenance marker; changed video bytes; owned identity breaker OPEN; owned copyright breaker OPEN; a second concurrent publish-owned; a null owned category. |

## 9. Keep / replace / new
| Item | Verdict |
|---|---|
| LOCKED_YOUTUBE_SCOPES (youtube_adapter.py:27-30); the existing factory token and vault dir | keep (no re-consent) |
| DPAPISecretVault secret names and plaintext-copy behaviour (vault.py:87-116) | keep (decision 5) |
| Vault constructor mkdir (vault.py:74) | replace: `create: bool = False`; only bootstrap-auth passes True |
| Vault tmp name `<name>.dpapi.tmp` (vault.py:82) | replace (mandatory, R1.14): `<name>.dpapi.<pid>.<uuid4>.tmp`, with a bounded retry of `replace()` on PermissionError. The daemon's owned telemetry refresh (youtube_adapter.py:71-73) and publish-owned share `auth_owned`. |
| L10 ramp (store.py:786-843), peak slots (youtube_adapter.py:33-61), COPYRIGHT_STRIKE_BREAKER name and values, ReleaseReceipt (release_gate.py:120-126) | keep (factory-scoped) |
| Spend algorithm (quota.py:79-108) | replace: conditional upsert (§4) |
| `SafetyCircuitBreakers.trip` (gc_and_breakers.py:36-54) | replace: `cooldown_minutes: int \| None`; None writes NULL |
| Implicit `DPAPISecretVault()` at daemon.py:172, runner.py:60, dashboard.py:36, run_burnin1_gta6.py:106 | replace with the profile's vault; make `auth_dir` required |
| `platform`-only keying (youtube_adapter.py:227, :265, :268, :457, :504; daemon.py:210, :335, :457-458, :615) | replace with platform + publisher_profile |
| `upload_bundle` order, defaults and UPDATE (:279-373); `is_mode_b` (:467-474); `bootstrap_oauth` return (:253-261); consent short-circuit and store-before-check (:71-77, :90-92) | replace (§2, §3, §4) |
| `publications` (store.py:196-213) | add 4 columns; **PK unchanged** (R1.11) |
| PKs of graduation and ledger (:268-283); `count_publications_since`, reserved slots (:845-875); outbox `INSERT OR REPLACE` (:972-990) | replace (§3, §4, §5) |
| Single vault/quota/publisher/telemetry in the daemon (daemon.py:172-181); telemetry SQL, bandits and rescue (:609-727); copyright breaker (gc_and_breakers.py:92-112); status and cockpit | replace (per profile) |
| run_burnin1_gta6.py:106-108 | retire, or rebuild on the hunter binding |
| telemetry_ledger.py | out of scope; precondition in §4 |
| `config/publisher_profiles.yaml` and validator; `publisher_registry`; `PublisherBinding`; `route()`; `migrate`; `publisher-verify`; `--force-consent`/`--expect-channel`; `breaker-reset`; `reconcile-uploading`; `remote_channel_id`, `uploaded_at`, `claim_owner`; identity breakers; `DaemonConfig.publisher_profiles_path`; `processing_status` write; intake-owned exact-copy check | new |

## 10. Tests
**Add:**
1. Validator, static part. Each of these is refused:
   - a duplicate vault_dir or breaker name;
   - a lane in two profiles;
   - two hunters;
   - `has_api_key` on a non-hunter;
   - forced-private with `allow_publish_at: true` under either graduation value;
   - an unknown key;
   - a lane string that is not a RightsMode.
   A relative path resolves against PROJECT_ROOT.
2. Validator, DB part. A renamed profile or changed breaker name against the registry gives `HALTED_PROFILE_CONFIG` with no exception, and the live breaker row is still the one read.
3. Degraded start. On a v0 database with new code, `AutonomousDaemon()` and `bootstrap()` do not raise; production gives `HALTED_SCHEMA_NOT_MIGRATED`; 0 radar quota spends; telemetry skipped. With an owned vault dir missing and a fake network error, construction and bootstrap do not raise.
4. Guard mismatch. A fake returning another id gives:
   - `WrongChannelError` and 0 insert calls;
   - videos_insert unchanged and shared_pool +1 on that profile only;
   - the identity breaker OPEN with `cooldown_until` NULL, still OPEN at `now_utc` +10 years;
   - the binding `POISONED`.
5. Guard cache. Two uploads through one binding make 1 `channels.list` call; a new binding makes another.
6. Guard refusals:
   - force-ssl missing from known `granted_scopes`;
   - unpinned;
   - `vault_dir` missing gives `AUTH_UNAVAILABLE` and no mkdir;
   - RefreshError gives `AUTH_UNAVAILABLE`, with a retry only after `auth_retry_sec`;
   - a client_id with no numeric prefix gives `PROJECT_UNRESOLVED`;
   - two profiles with one project key.
7. Post-upload check. A different or missing `snippet.channelId` gives `WRONG_CHANNEL_UPLOADED`, a latched breaker and a poisoned binding. An unlisted or private+publishAt upload gets exactly one `videos.update(part="status")` with no publishAt, and 0 delete calls. The next upload through that binding makes 0 inserts.
8. Pin flow:
   - a non-hunter bootstrap or pin while the hunter is unpinned: 0 API calls;
   - a typed id that differs from the seen id: exit 4;
   - a legacy item with another channelId: refused;
   - an owned id equal to the factory pin or a factory `remote_channel_id`: refused;
   - success writes the registry and the legacy `remote_channel_id` in one transaction.
9. Commit-after-verify. If force-consent returns another channel, no refresh_token or a missing scope, the old token bytes are unchanged and no backup is written. On success a backup is written and the token replaced. `run_local_server` receives `prompt="select_account consent"`.
10. Routing matrix. Each makes 0 API calls and leaves the ledger unchanged:
    - a Mode B row with the owned adapter;
    - an owned row with the factory adapter;
    - a NULL profile;
    - an edit_plan mismatch;
    - a row profile that disagrees with the EDL;
    - MODE_A_OWNED without the provenance marker;
    - an unmapped mode.
11. Media. Each makes 0 spends:
    - an absolute or `..` `video_path`;
    - bytes changed after export;
    - a sha that differs from the artifacts row.
12. Claim:
    - two claims on one row: exactly one succeeds;
    - two runs at cap−1: exactly one insert;
    - an exception before the insert releases the claim;
    - an exception after it keeps `UPLOADING`, which counts toward the cap and is never retried;
    - a stale claim gives `HALTED_UNRECONCILED_UPLOAD`;
    - outbox creation on an `UPLOADING` or uploaded row is refused, the row is unchanged and its analytics rows survive.
13. Owned privacy. None or a publishAt is refused; `resolve_upload_privacy` is never called.
14. Cap isolation, with `COALESCE(uploaded_at, created_at)` and `UPLOADING` counted.
15. Graduation isolation. An owned clean soak or hazard leaves the factory row byte-identical; owned `REPORT_ONLY` makes 0 delete calls.
16. Quota:
    - per-profile isolation;
    - a hunter with no factory key and an owned-dir key fixture: 0 HTTP calls (API-key spy), and no `search_list`/`batch_get_stats` rows for owned;
    - two interleaved connections: the final units equal the sum;
    - over-cap: rowcount 0 gives `QuotaExceededError`.
17. Migration fixture: counts, sums, attribution, registry rows, idempotence, rollback (user_version stays 0), abort on a non-MODE_B legacy row, and the same index list as a fresh v1 database.
18. Telemetry: per-profile selection and LIMIT; 0 bandit updates for owned; `AUTH_UNAVAILABLE` skip; the rescue uses the row's profile binding.
19. Copyright breakers. Two owned `STAGED_HAZARD` rows within 7 days trip `COPYRIGHT_STRIKE_BREAKER_OWNED` with `cooldown_until` NULL, and publish-owned then makes 0 API calls. The factory count and semantics (`STAGING_ABORTED_CLAIM`, 2 in 7 days, 24 h) are unchanged.
20. Daemon pre-check. Factory unverified or identity breaker OPEN gives `HALTED_PUBLISHER_UNVERIFIED`: 0 downloads, 0 renders, candidate status unchanged.
21. Status per profile, with no mkdir.
22. Funnel. Owned null gives 0 footer lines; footers of the legacy factory bundles are identical before and after.
23. Vault. Two processes writing one secret name never collide on the tmp file, and the final file decrypts to one of the payloads.
24. Intake-owned. A `short.mp4` or provenance asset equal to any artifact or source sha256 of a MODE_B job is refused before any write. No `NicheProfile.default_rights_mode` is MODE_A_OWNED (profiles.py:36, :62, :88, :113).

**Update:**
- AST collaborator contract (test_daemon_telemetry_loop.py:182-216): per-profile dicts drop out of the walk silently. Extend `COLLABORATORS`.
- The `_make_daemon` spy.
- Every `AutonomousDaemon(cfg)` constructor: add a profiles fixture path and a scratch DB with registry rows. Files: test_breakout_ranking.py:165, test_daemon_telemetry_loop.py:165, test_hook_doctor_and_daemon.py:241, test_seed_identity.py:131, test_source_diversity_cap.py:141, test_theme_intents.py:204.
- test_theme_intents.py:267-271 inspects `run_one_production_cycle` source. Keep the `run_clip_factory_job` call with `theme_intent`.
- Graduation tests that pass `'youtube'`.
- test_phase4_5_6_full.py:241-320. Rebuild with real jobs, edit_plans (EDL with rights_mode) and artifacts rows, and one publications row per upload carrying `publisher_profile`. Reasons:
  - it uploads 5 times through one row, `pub_01` (:275, :282-288);
  - it uses remote ids that have no row (:297, :299, :313);
  - `QuotaGovernor` needs a profile (:245, :278);
  - the fake must answer `channels.list` and return `snippet.channelId` (:180);
  - `upload_bundle` now needs `category_id`.
- test_phase4_5_6_full.py:415-419: the seeded `STAGING_ABORTED_CLAIM` rows need `publisher_profile`.
- test_monetization_funnel_wiring.py:242-250: give it real plan rows instead of `edit_plan_id=None` against `"edl_1"`, a profile on `QuotaGovernor`, and a fake response at :70 that returns `snippet.channelId`.
- test_hook_doctor_and_daemon.py:222-223: a profile on `QuotaGovernor`, and a row for `yt_403_test`.
- **Unchanged** (R1.16):
  - test_monetization_funnel_wiring.py:215: the handle comes from the test's own fixture (:30);
  - test_contracts_and_store.py:183-205: it asserts a subset with `assertIn`, so the new registry table does not break it.

## 11. Risks
- **The owned pin is still trust-on-first-use.** It rests on the Studio id the operator types. The factory pin also has the legacy-upload anchor.
- **The project key comes from the client_id format.** The format is not measured; if it does not parse, the binding refuses (fail closed). It is measured in the P3b.2 gate.
- **The factory ledger may mix two projects.** Whether the factory API key and OAuth client share a project is not measured (Q4).
- **Migration needs a hard daemon stop.** A graceful stop never works (FC-1, design :283). Old code against a v1 database must fail closed; the §5 gate measures this.
- **Owned analytics read near zero while private.** Private owned videos yield 0 views and `BELOW_MIN_VIEWS` until the operator flips them public. privacy_status is never refreshed. The per-profile LIMIT removes the crowding.
- **Plaintext copies double.** Two directories now hold plaintext client and token copies (decision 5, accepted). Token backups are DPAPI-encrypted.
- **The owned token may expire weekly** if the new project's consent screen is in Testing status. That gives `AUTH_UNAVAILABLE` with retries, not a crash. Check it in Cloud Console.
- **Status and cockpit swallow exceptions** (cockpit.py:98-99, :109-110). A bad config shows as a degraded code or `{"error"}`.
- **The live COPYRIGHT_STRIKE_BREAKER** expires 2027-12-03 (mode=ro) and will then auto-reset. Moving it to M4 belongs to P1, not to A1.
- **The exact-copy check catches only byte-identical media.** Owned provenance stays self-declared for re-encodes (collab design :278).
- **Ledger undercount** from gates on copies is accepted and logged (§8).

## Review fixes rejected
- **R2.7a, `media_sha256` in ReleaseReceipt.** Rejected. ReleaseReceipt is `extra="forbid"` with a v1 literal (release_gate.py:120-126), so the field forces a receipt schema bump. The `artifacts.sha256` row, written by the same export or intake run (service.py:964, :1004-1012), already ties the bytes to DB provenance. The path containment and recompute parts are accepted.
- **R1.4, read `project_id` from the client config.** Replaced by the `client_id` prefix of the loaded token. The token's client is the one that is billed, it is present whenever a binding can work, and the factory's `client_secrets.dpapi` presence is not measured.
- **R2.5, ledger keyed directly by project number.** Keyed by profile instead, with the registry's UNIQUE `project_key` making profile and project 1:1. The radar spends before any OAuth load (daemon.py:306-312), so a project-number key would block hunting until a pin exists.
- **R1.7, a separate `ENDPOINT_COSTS` key or an endpoint column.** Rejected. A new key still lands in shared_pool, and an endpoint column would be a third PK rebuild. The reviewer's own alternative is taken: no status claim, spy tests instead.
- **R2.4, an operator rename CLI.** Deferred. P3b needs no rename; until such a CLI exists, a config/registry mismatch halts.
- **R1.15, adding gate units to the live ledger.** Rejected. It adds a writer to the live database while the daemon runs, for a few logged units against a 15% reserve. The undercount is accepted and logged instead.
- **R2.3, "no further writes until the process restarts".** Rejected as worded; no restart is needed. The poisoned binding is dropped, and a new one is built only after the operator resets the breaker, and it re-verifies.
- **Evidence corrections; the fixes still stand:**
  - R2.10: bootstrap does make network calls (handle resolution, daemon.py:225-269), but its errors are caught per row.
  - R1.1: the radar's spend is inside try/except (:310-317) and would only log. The crash points are `get_graduation_state` at :210 and :335.

## Open questions for the operator
1. **Owned daily cap:** fixed at 1/day (the approved report's 1/day until 10 clips are evaluated, design :180), or another value? Should it ever ramp?
2. **Owned soak hazard** (region block or rejection): REPORT_ONLY and keep private (proposed), or keep today's auto-delete (youtube_adapter.py:470-474)? Is the owned breaker threshold right: 2 hazards in 7 days, latched until you reset it (proposed)?
3. **Funnel footer on the owned channel:**
   - none (proposed default);
   - a fixed niche per channel (config only);
   - a niche declared per video (needs a schema change, because contracts.py:244 and :268 forbid extra fields).
4. **Factory API key project:** is it in the same Cloud project as the factory OAuth client? You can read this in Cloud Console. If not, should the hunter get its own ledger profile?
5. **Legacy rows:** resolved by design. Factory `publisher-verify --pin` reads all legacy uploads in one `videos.list` call: 1 unit, not 7 (quota.py:26 charges per request; youtube_adapter.py:384 spends per call). Google's per-request pricing with several ids is not measured here. **Decision needed:** if some legacy ids are not returned (deleted in Studio), may the pin rest on the returned subset? Proposed: yes, if at least one is returned and all returned ones match; the missing rows keep `remote_channel_id` NULL.
6. **Timers:** `auth_retry_sec` (proposed 900 s) and `upload_claim_stale_min` (proposed 60 min). Neither upload time nor refresh failure rate is measured.

In plain words: the goal is to keep the factory's clips of other people's videos and your own Shorts on two separate channels. Each channel gets its own login, quota count and daily limit, and nothing can land on the wrong one. Rev2 takes the 28 review findings and closes each gap with one general mechanism. Before writing anything, the code checks with Google which channel and which Cloud project a login belongs to. A wrong-channel result locks that channel until you reset it by hand, and it no longer unlocks itself after 2 hours. Channel pins sit in the database and are written only after a code check, so they cannot be typo'd or renamed by accident. Every upload first claims its database row and checks the exact file bytes, so two runs or a crash cannot double-post or swap files. A bad login or an old database now makes the daemon wait instead of crash, and the 7 fleet rigs keep running. Two review fixes were rejected because they cost more than they protect, and three were replaced by a simpler mechanism; the reasons are listed above. Proof: not measured. Nothing has been built or run. The only measurement is one read-only database query in this pass: 7 uploads, all with remote ids and all Mode B, 2 of them private with publishAt, and batch_get_stats now at 162. Every step carries a before/after gate on a database copy.