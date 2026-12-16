# Addendum A1: Two-channel split (factory Mode B channel + owned channel)

**Status:** design only. Nothing has been run or built. It adds to the approved design (crucial-project-collab-design.md) and replaces these parts of it: decision 3's "They share the factory's daily cap" (:9), guardrail 2's "Owned uploads count against the same daily cap" (:180), the shared-cap risk (:279) and P4 gate (a) (:251).
**Lands as:** a new **P3b**, after P1. It can run alongside P2 and P3 and must be finished before P4.

## 0. Naming (avoid three existing meanings of "profile")
- `jobs.profile` is the content profile (store.py:36).
- `_channel_profile_map` maps source channels to niches (daemon.py:153-162).
- New name: **publisher profile**. It lives in the config file `config/publisher_profiles.yaml`, the DB column `publisher_profile` and the CLI flag `--publisher-profile`. Code never contains a profile name as a literal. It finds a profile by its lane (`route(RightsMode)`) or by the `hunter: true` flag.

## 1. Publisher profile (data, no secrets)
```yaml
schema_version: apex.publisher_profiles.v1
profiles:
  factory:
    platform: youtube
    lanes: [MODE_B_TRANSFORMATIVE]
    vault_dir: "%LOCALAPPDATA%\\clippipe\\auth"      # existing dir (vault.py:12); nothing moves
    expected_channel_id: null                        # operator pins in P3b.2
    display_handle: "@xellxz1"                       # replaces literal at cockpit.py:298
    cloud_project_label: "<factory project label>"   # quota ledger key
    has_api_key: true
    hunter: true                                     # sole key/project the hunter may use
    daily_cap: {source: graduation}                  # L10 ramp, store.py:786-843
    graduation: L10_RAMP
    privacy: {mode: graduation, allow_publish_at: true, notify_subscribers: false}
    on_soak_hazard: DELETE_AND_STRIKE_SOURCE         # today: youtube_adapter.py:470-474
    licensed_content_is_hazard: true                 # today: is_mode_b=True, :471
    breakers: {copyright: COPYRIGHT_STRIKE_BREAKER, identity: PUBLISHER_IDENTITY_FACTORY}
    telemetry: {enabled: true, bandit_feedback: true, limit: 15}
    funnel: {offers_path: config/affiliate_offers.yaml}
    category_id: {source: niche_map}                 # daemon.py:70-75
  owned:
    platform: youtube
    lanes: [MODE_A_OWNED]
    vault_dir: "%LOCALAPPDATA%\\clippipe\\auth_owned"
    expected_channel_id: null                        # pinned in P3b.4
    display_handle: null
    cloud_project_label: "<owned project label>"
    has_api_key: false
    hunter: false
    daily_cap: {source: fixed, value: 1}             # Q1
    graduation: NONE
    privacy: {mode: forced, value: private, allow_publish_at: false, notify_subscribers: false}
    on_soak_hazard: REPORT_ONLY                      # Q2
    licensed_content_is_hazard: false
    breakers: {copyright: COPYRIGHT_STRIKE_BREAKER_OWNED, identity: PUBLISHER_IDENTITY_OWNED}
    telemetry: {enabled: true, bandit_feedback: false, limit: 15}
    funnel: {offers_path: null}                      # Q3: no footer until decided
    category_id: {source: fixed, value: null}        # operator supplies before P4
```
**Validator.** It runs at load and fails closed: on any violation no binding is built, publishing refuses, and the daemon production cycle returns `HALTED_PROFILE_CONFIG`.
- Each RightsMode appears in at most one profile's `lanes`.
- `vault_dir` (after env expansion, resolved and case-folded), `cloud_project_label` and `expected_channel_id` (when set) are unique across profiles. Duplicate project labels enforce operator decision 2.
- Exactly one profile has `hunter: true`. It must have `has_api_key: true` and its lanes must include MODE_B_TRANSFORMATIVE.
- `graduation: NONE` requires `privacy.mode: forced` with private and `allow_publish_at: false`.
- `expected_channel_id: null` marks the profile as unpinned. Bootstrap and verify are allowed; every write call is refused.
- Add `DaemonConfig.publisher_profiles_path`, defaulting to the file above. It must be a DaemonConfig default because fleet/unified_daemon.py:422 passes no other arguments, so a CLI-only flag never reaches the 24x7 daemon.

## 2. Fail-closed wrong-channel guard
**Scopes: no re-consent; the existing token is unchanged.**
- `channels.list` accepts `youtube.force-ssl` (youtube.v3.json:788-794), and `mine` returns the authenticated user's channel (:756-760).
- The locked scopes request force-ssl (youtube_adapter.py:27-30).
- force-ssl is the only Data API scope ever requested, and 7 `videos.insert` calls succeeded (the ledger shows 7 videos_insert units, per lane). videos.insert accepts force-ssl (youtube.v3.json:3814-3819). This strongly implies force-ssl was granted. That is an inference; the stored grant was not measured.

**Mechanism: a new `PublisherBinding(profile)`, the only object that hands out credentials.**
1. `vault = DPAPISecretVault(profile.vault_dir)`, then `creds = _load_or_refresh_credentials(vault)` (youtube_adapter.py:64-93).
2. If `creds.granted_scopes` is known and lacks force-ssl, refuse with `SCOPE_MISSING`. granted_scopes is filled at consent (google_auth_oauthlib/helpers.py:148) and on refresh (credentials.py:454-457), but `to_json` does not persist it (:560-570), so it is often None. None means unknown, not a failure.
3. If `expected_channel_id` is null, refuse writes with `UNPINNED`.
4. Run `quota[profile].spend("channels.list", 1)`. That is 1 shared_pool unit on that profile's project ledger (quota.py:27).
5. Call `channels().list(part="id", mine=True)`. Require exactly one item whose id equals `expected_channel_id`. On mismatch or zero items, raise `WrongChannelError(seen, expected)`, trip `breakers.identity`, and log. Before this check, no `videos.insert` spend or call has happened.
6. **Cache.** The verified id is held in memory with the Credentials object and is never written to disk. The Data API client and the Analytics client of that profile share that one object, so telemetry is guarded too; today each adapter loads separately (:249, :574).
   - The in-memory transport refreshes keep the same refresh token, so identity does not change while the process runs.
   - **Invalidation:** any token change on disk takes effect only through a new vault load, and every load re-verifies. No path builds a client from unverified credentials.
   - **Cost:** 1 unit per binding load. That is one per profile per daemon start and one per CLI run.
7. **Post-upload check, no API cost.** Read `snippet.channelId` from the insert response (VideoSnippet.channelId, youtube.v3.json:12232-12243, per lane) and store it as `remote_channel_id`. On mismatch, set row status `WRONG_CHANNEL_UPLOADED`, trip the identity breaker, and do not auto-delete.
8. **Injected fake clients go through the guard too.** Test fakes must answer `channels().list`.

If a later refresh reports force-ssl missing, run `bootstrap-auth --publisher-profile factory --force-consent`. It replaces only the factory token, in place, with the same client. The operator picks the factory channel, and the guard re-verifies.

## 3. Lane-to-profile routing (enforced from DB provenance, not from a flag)
- **Source of truth:** `edit_plans.edl_json.rights_mode` for `publications.edit_plan_id` (contracts.py:189).
  - Mode B rows: the daemon hard-codes MODE_B at daemon.py:513 and :541.
  - Owned rows: M2 provenance yields MODE_A_OWNED only when every origin is on the allowlist (design :90).
  - ReleaseReceipt has no rights_mode (release_gate.py:120-139), so do not read it from the bundle file.
- **At outbox creation:** `create_publication_outbox` (store.py:972-990) takes a required `publisher_profile = route(active_plan.rights_mode)`. Update service.py:968-973 and intake-owned (M1 step 7) to pass it.
- **At publish:** the adapter is bound to profile P, and `upload_bundle` refuses with `PublisherRoutingError` before any spend unless all of these hold:
  - `row.publisher_profile == P`
  - `route(edl.rights_mode) == P`
  - `bundle.edit_plan_id == row.edit_plan_id` and `bundle.platform == row.platform`
  - the row's `publisher_profile` is NOT NULL

  The UPDATE at :356-373 adds `AND publisher_profile = ?`.
- **Other writes** (`apply_thumbnail`, `abort_staged_publication`, `rotate_packaging`, `upload_caption_track`; :410-458, :514-557) look up the row by remote_video_id and require `row.publisher_profile == P`.
- **Privacy:** when `privacy.mode` is forced, `privacy_status` must equal the forced value and `publish_at_iso` must be None. `resolve_upload_privacy` (:263-277) is never called. A None privacy on a forced profile is refused (today it silently falls into the graduation ramp, :290-291).
- **Reorder `upload_bundle`:** routing, then privacy, then the file-exists check, then the guard, then `spend("videos.insert")`, then the insert. Today the spend at :295 comes before the file check at :297-299.

## 4. Per-profile caps, graduation, quota, breakers, analytics, funnel, status
- **Cap:**
  - `count_publications_since(platform, publisher_profile, hours)` counts by `COALESCE(uploaded_at, created_at)`. `upload_bundle` sets `uploaded_at`. Today created_at is outbox time (store.py:845-859), which mistimes owned rows that are uploaded long after intake.
  - The factory cap stays at daemon.py:457-468, with the profile derived from `route(MODE_B)`.
  - publish-owned checks the owned `daily_cap` before any API call.
  - `list_reserved_publish_slots` (store.py:861-875) becomes per profile.
- **Graduation:**
  - Key `(platform, publisher_profile)`.
  - `record_burn_in_outcome` (:457, :504) runs only for `L10_RAMP` profiles.
  - `get_graduation_state` may auto-insert (store.py:759-768) only for a configured L10_RAMP profile.
  - `select_next_niche` and bootstrap (daemon.py:210, :335) use the factory key.
  - `finalize_clean_soak`'s `is_mode_b` flag (:467, :471) is replaced by `licensed_content_is_hazard` and `on_soak_hazard`. Owned `REPORT_ONLY` marks the row `STAGED_HAZARD` and keeps the video private: no delete, no source strike.
- **Quota:**
  - `QuotaGovernor(store, cloud_project=<label>, bucket_caps=<profile or DEFAULT>)`. `cloud_project` is required (today quota.py:48-57 has no project argument).
  - Ledger key `(quota_date_pt, cloud_project, bucket)`.
  - `snapshot_today` reports per project.
  - Analytics calls stay unmetered (youtube_adapter.py:565-567). Do not invent a cap; record "not measured".
- **Breakers:**
  - `evaluate_copyright_breaker` (gc_and_breakers.py:92-112) counts `WHERE publisher_profile = ?` and trips that profile's `breakers.copyright`.
  - The factory keeps the existing name, so the OPEN row keeps its meaning and is not migrated.
  - M4 `OPERATOR_PAUSE_ALL_PUBLISHING` gates both profiles; `OPERATOR_PAUSE_THIRD_PARTY` gates profiles whose lanes include MODE_B.
- **Analytics:**
  - One telemetry adapter per profile, built from that profile's binding.
  - Selection (daemon.py:608-627) adds `AND p.publisher_profile = ?` with its own LIMIT, and uses `COALESCE(uploaded_at, created_at)` for the cutoff and start date.
  - Bandit updates (:706-709) run only when `bandit_feedback` is true. That removes the gta6 defaults at :657 and :663 for owned rows.
  - If a binding is missing or unverified, its rows are skipped with `AUTH_UNAVAILABLE`. Nothing falls back to another profile.
- **Funnel:**
  - `offers_path` comes from the profile; null means no footer, and enrichment is skipped.
  - The factory's footer and its handle line (youtube_adapter.py:139, :153, :205-207) are unchanged.
- **Status (M7):** `build_status_snapshot` (dashboard.py:23-85) returns `publisher_profiles: [{name, lanes, expected_channel_id, auth_status, cap or graduation, uploads_24h, quota_today_pt}]`.
  - Use a non-creating auth check. The vault constructor mkdirs (vault.py:74), so status would otherwise create `auth_owned`.
  - The cockpit header and recent publications (cockpit.py:80-90, :298) show the profile and `display_handle`.

## 5. Schema v1 and migration (operator-run CLI, never in `initialize()`)
**Why a CLI:** there is no migration mechanism today (user_version 0, per lane). Every process that builds a store, including the cockpit on every GET, re-runs SCHEMA_SQL (store.py:299-316; cockpit.py:108). An index on a new column inside SCHEMA_SQL would crash all of them on the old database.

**DDL deltas:**
- `publications`: ADD COLUMN `publisher_profile TEXT` (nullable; NULL is refused at publish, fail-closed), `remote_channel_id TEXT`, `uploaded_at TEXT`. Then create the index `(publisher_profile, platform, uploaded_at)` in the migration only.
- `publisher_graduation_state`: rebuild with PK `(platform, publisher_profile)`.
- `api_quota_ledger`: rebuild with PK `(quota_date_pt, cloud_project, bucket)`.
- Rebuild is required because SQLite cannot alter a PK, and the old PKs would still forbid a second profile or project. No foreign key references either table (per lane). `publications` is not rebuilt, because analytics_snapshots and retention_curves CASCADE from it (store.py:217, :234).
- No change to: circuit_breakers, bandit_arms (0 pulls), analytics_snapshots, retention_curves (0 rows each), and everything else.
- `SCHEMA_SQL` carries the v1 shapes for fresh databases. `initialize()` sets user_version=1 only when it created `publications`. On a v0 database the new code refuses to publish and returns `HALTED_SCHEMA_NOT_MIGRATED`.

**Attribution rule (no IDs named):**
- Each legacy publication goes to `route(edl.rights_mode)`.
- Abort the whole migration if any row has no plan, an unparsable EDL, or routes to a profile other than the one whose `vault_dir` is the pre-split vault (the only vault that ever uploaded: daemon.py:172, runner.py:60).
- The single graduation row and all ledger rows go to that profile and its `cloud_project_label`. The unexplained search_list unit is included.

**Command:**
```
python -m video_factory.ops.runner --db <path> migrate --to 1 [--dry-run]
```
It takes BEGIN EXCLUSIVE, refuses unless user_version is 0 and the profile config is valid, and prints JSON with before and after values. It commits only when every in-transaction check matches; otherwise it rolls back and exits 1.

**Gate, on a copy taken with the daemon stopped (D5):**
- Read each value from the same copy immediately before migrating. The lane reading for reference: publications 7, ledger 9 rows (videos_insert 7, shared_pool 457, batch_get_stats 160, search_list 1), graduation 1 row (ORGANIC_PUBLIC_RAMP / 7 / cap 2), breakers 2.
- After: identical counts and per-bucket sums. All 7 rows have `publisher_profile` = the factory profile. The graduation row is field-identical apart from the new key. `foreign_key_check` is empty, `quick_check` is ok, user_version is 1.
- A second run exits non-zero with no change.
- A forced failure leaves user_version 0 and counts unchanged. Measure this; do not assume the pragma is transactional.
- Old code against the v1 copy: `QuotaGovernor.spend` must fail before any HTTP call (an ON CONFLICT target mismatch is expected; measure it).

## 6. Onboarding the new channel (operator only; Claude never touches secret files)
Before you start, in the new Cloud project: enable YouTube Data API v3 and YouTube Analytics API, and check the consent-screen publishing status. Both are not measured here.

PowerShell, as the operator:
```powershell
$owned = Join-Path $env:LOCALAPPDATA 'clippipe\auth_owned'
New-Item -ItemType Directory -Force $owned
Move-Item -LiteralPath "$env:USERPROFILE\Downloads\<exact downloaded client_secret file name>.json" -Destination $owned
& 'C:\lab\crucial project\.venv\Scripts\python.exe' -m video_factory.ops.runner --db '<copy or live db path>' bootstrap-auth --publisher-profile owned
```
- **The client file is picked up** because the new directory holds no `client_secrets.dpapi`, so the newest `client_secret*.json` is migrated (vault.py:87-107). The plaintext copy stays there, per operator decision 5.
- **Pick the new channel in the browser.** A channel picker for multi-channel accounts is not measured here.
- **What bootstrap does:** it runs the identity check (1 unit on the owned ledger) and prints `{channel_id, channel_title, matches_expected: null}`. Compare it with Studio, then set `owned.expected_channel_id` in the config.
- **If you picked the wrong channel**, re-run with `--force-consent`. This new flag skips the existing-token short-circuit at youtube_adapter.py:71-77. Until then the guard refuses everything for that profile.
- **Never bootstrap the owned channel against the default vault.** It would silently return the factory token (:71-77) and ignore the new client JSON (vault.py:98-100). `--publisher-profile` is required, and the validator refuses duplicate `vault_dir` values.
- **Pin the factory channel without re-consent:**
  ```
  ...runner --db <copy> publisher-verify --publisher-profile factory
  ```
  This costs 1 unit on the factory ledger. Compare the printed id with Studio, then pin it.

## 7. No quota sharding
- The hunter's API key and quota come only from the `hunter: true` binding. That covers forHandle at daemon.py:225 and :241-245, and batchGetStats at :306-312. Any future search.list also goes through it.
- `load_youtube_api_key` (vault.py:118-120) is never called on a profile with `has_api_key: false`; it raises.
- A missing key or a `QuotaExceededError` ends the hunter step (as at :226-227 and :314-315). No code iterates over profiles.
- The owned project's ledger must never show search_list, batch_get_stats or forHandle units. Enforce this in tests and show it in status.

## 8. Phasing
| Step | Change | Gate (DB copy + scratch jobs root) |
|---|---|---|
| P0 add-on | No code. Take a mode=ro baseline of the counts and sums in §5. The operator reads the factory channel id in Studio. | Values recorded with a timestamp. |
| P3b.1 | Profiles config and validator, schema v1, `migrate`, store APIs that take a profile, `HALTED_SCHEMA_NOT_MIGRATED`. | §5 gate. `daemon --once --dry-run --dashboard-port 0`: before (v0 copy, new code) `HALTED_SCHEMA_NOT_MIGRATED`; after (v1 copy) the same action as old code on the v0 copy (today `HALTED_COPYRIGHT_BREAKER`, or the M4 halt code after P1). Unit OK count not lower; replay 7/7. |
| P3b.2 | PublisherBinding and guard, routing, `publisher-verify`, `bootstrap-auth --publisher-profile/--force-consent`, post-upload channelId record. | Fake-client tests (§10). Factory `publisher-verify` on the copy: before, no channel id is readable anywhere; after, the printed id equals the Studio id, then pin. Negative: a scratch config with a wrong expected id exits 4, videos_insert is unchanged, and the factory shared_pool is +1. |
| P3b.3 | Per-profile daemon bindings, cap, graduation, telemetry, breakers, status, funnel; hunter pinned. | Dry-run tick matches the P3b.1 result. Ledger: hunter units only under the factory label; owned label has 0 rows. Status JSON has 2 profile blocks; the owned block shows auth false and no directory is created. Seeded scratch rows: an owned upload leaves the factory `uploads_24h` and the graduation row unchanged. |
| P3b.4 | Operator onboarding (§6). The vault write is live; ledger units go to the copy. | Owned `auth_status`: before all false; after `has_client_secrets` and `has_oauth_token` true. The owned id differs from the factory id. Factory `publisher-verify` still returns the factory id, proving its token was not overwritten. Owned videos_insert is 0. |
| Live cut-over | Stop the daemon, take a snapshot, run `migrate` live, deploy, restart. | The §5 numbers on live. The daemon log shows a factory identity check ok, and the owned check ok or `AUTH_UNAVAILABLE`. |
| P4 (amended) | publish-owned uses the owned binding. | (a) The owned project's videos_insert +1; the factory's unchanged. One new row with `publisher_profile` owned and `remote_channel_id` equal to the owned id. `processing_status` NOT NULL needs a new write in `finalize_clean_soak`; today nothing writes it (:383-408, :495-502). (b) publish-owned on a Mode B bundle, and with a swapped expected id, both make 0 videos.insert calls. |

## 9. Keep / replace / new
| Item | Verdict |
|---|---|
| LOCKED_YOUTUBE_SCOPES (youtube_adapter.py:27-30); the existing factory token and vault dir | keep (no re-consent) |
| DPAPISecretVault secret names and plaintext-copy behaviour (vault.py:72-116) | keep (decision 5); per-profile `auth_dir` via the existing parameter |
| L10 ramp (store.py:786-843), peak slots (:33-61), spend algorithm (quota.py:79-108), COPYRIGHT_STRIKE_BREAKER name, M4 rows | keep, factory-scoped |
| Implicit `DPAPISecretVault()` default at daemon.py:172, runner.py:60, dashboard.py:36, run_burnin1_gta6.py:106 | replace with the profile's vault; make `auth_dir` required |
| `platform`-only keying (youtube_adapter.py:227, :265, :268, :371, :457, :504; daemon.py:210, :335, :457-458, :615) | replace with platform + publisher_profile |
| `upload_bundle` order and UPDATE (:290-373); `is_mode_b` (:467-474); `bootstrap_oauth` return (:253-261); consent short-circuit (:71-77) | replace (§2, §3, §4) |
| PKs of publications, graduation and ledger; `count_publications_since`; reserved slots; outbox (store.py:196-213, :268-283, :845-875, :972-990) | replace (§5) |
| Single vault/quota/publisher/telemetry in the daemon (daemon.py:172-181); telemetry SQL and bandits (:608-709); copyright breaker (gc_and_breakers.py:92-112); status and cockpit | replace (per profile) |
| run_burnin1_gta6.py:106-108 | retire, or rebuild on the factory binding |
| vault tmp name `<name>.dpapi.tmp` (vault.py:82) | replace with a per-process tmp suffix (optional). The daemon (owned telemetry) and publish-owned share the owned directory. |
| `config/publisher_profiles.yaml` and validator; `PublisherBinding`; `route()`; `migrate`; `publisher-verify`; `--force-consent`; `remote_channel_id` and `uploaded_at`; identity breakers; `DaemonConfig.publisher_profiles_path`; `processing_status` write | new |

## 10. Tests
**Add:**
1. Validator: refuses a duplicate vault_dir, project label or expected id; a lane in two profiles; two hunters; an owned profile with `has_api_key: true`; a forced-private profile with publishAt allowed.
2. Guard with a fake client returning another id: `WrongChannelError`; the insert call count is 0; videos_insert ledger unchanged; shared_pool +1 on that project only.
3. Guard cache: two uploads through one binding make 1 `channels.list` call; a new binding makes another.
4. Guard: granted_scopes without force-ssl leads to refusal; an unpinned profile leads to refusal.
5. Routing matrix: a Mode B row with the owned adapter, an owned row with the factory adapter, a NULL profile, an edit_plan mismatch, and a row profile that disagrees with the EDL. Each makes 0 API calls and leaves the ledger unchanged.
6. Owned privacy: None or a publishAt is refused; `resolve_upload_privacy` is never called.
7. Cap isolation, with `COALESCE(uploaded_at, created_at)`.
8. Graduation isolation: an owned clean soak or hazard leaves the factory row byte-identical; owned `REPORT_ONLY` makes 0 delete calls.
9. Quota isolation. Hunter with no factory key and an owned-dir key fixture: 0 HTTP calls, and the owned ledger stays empty.
10. Migration fixture: counts, sums, attribution, idempotence, rollback, and abort on a non-MODE_B row.
11. Telemetry: per-profile selection and LIMIT; 0 bandit updates for owned; `AUTH_UNAVAILABLE` skip.
12. Copyright breaker scoping.
13. Status per profile with no mkdir.
14. Funnel: owned null gives 0 footer lines; footers of the 7 factory bundles are identical before and after.

**Update (per lane):**
- AST collaborator contract: per-profile dicts drop out of the walk silently (test_daemon_telemetry_loop.py:182-222). Extend `COLLABORATORS`.
- The `_make_daemon` spy.
- Seeded publications without a profile.
- Every `AutonomousDaemon(cfg)` constructor: add a profiles fixture path (6 files).
- test_theme_intents.py:267-271 (inspects source).
- Graduation tests that pass `'youtube'`.
- The upload/soak/claim tests (test_phase4_5_6_full.py:241-320): fakes must answer `channels.list`.
- The @xellxz1 funnel assertion (test_monetization_funnel_wiring.py:215).
- The table list in test_contracts_and_store.py:183-204.

## 11. Risks
- **Pinning is trust-on-first-use.** The guard is only as good as the operator's Studio comparison.
- **Factory ledger may already mix two projects.** Whether the factory API key and OAuth client share a project is not measured (Q4).
- **Migration needs a hard daemon stop.** A graceful stop never works (FC-1, design :283). Old code against a v1 database must fail closed; this is measured in the §5 gate, not assumed.
- **Owned analytics read near zero while private.** Private owned videos yield 0 views and BELOW_MIN_VIEWS until the operator flips them public. privacy_status is never refreshed (lane). The per-profile LIMIT removes the crowding.
- **Plaintext copies double.** There are now two directories holding plaintext client and token copies (decision 5, accepted).
- **Owned token may expire weekly.** If the new project's consent screen is in Testing status, Google documents a short refresh-token lifetime. Not verified here; check it in Cloud Console.
- **Status and cockpit swallow exceptions** (cockpit.py:98-99, :109-110). A bad profile config shows up as `{"error"}`, not as a crash.

## Open questions for the operator
1. **Owned daily cap:** fixed 1/day (the approved report's 1/day-until-10-evaluated, design :180), or another value? Should it ever ramp?
2. **Owned soak hazard** (region block or rejection): REPORT_ONLY and keep private (proposed), or keep today's auto-delete (youtube_adapter.py:470-474)?
3. **Funnel footer on the owned channel:**
   - none (proposed default);
   - a fixed niche per channel (config only);
   - a niche declared per video (needs a schema change, because contracts.py:244 and :268 forbid extra fields).
4. **Factory API key project:** is it in the same Cloud project as the factory OAuth client? You can read this in Cloud Console. If not, should the hunter get its own ledger label?
5. **Legacy rows:** before migrating, should the 7 rows be verified with `videos.list` (7 shared_pool units on the factory project), or is the single-vault plus MODE_B attribution enough?

In plain words: the goal is to keep the factory's clips of other people's videos and your own Shorts on two separate channels, each with its own login, quota count and daily limit. The design puts each channel's settings in a config file. Before any upload, the code asks Google which channel the login belongs to and stops if it is the wrong one. It works out which channel a video belongs to from the video's rights record in the database, not from a command-line flag. Existing data moves under the factory channel only if row counts and totals match exactly. This blocks both cross-uploads (factory clips onto your channel, your Shorts onto the factory channel) and stops your Shorts from using up the factory's daily limit. Proof: not measured. Nothing has been built or run yet; every step has a before/after gate on a database copy.