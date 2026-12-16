# Crucial project x creator toolkit: collaboration design

## Operator decisions (2026-12-03, answered in chat)
1. **Two paths** = the APEX-2027 factory (Path A) and the creator toolkit (Path B). Confirmed.
2. **Mode B continues, "very surgical at subject/themes".**
   - Mode B is not retired. It needs a theme/subject selection mechanism, which is designed in a separate addendum awaiting approval.
   - Mode B production stays paused until that addendum is approved and built.
   - Whether Kokoro narration counts as the original layer (D1/D2) is still open.
3. **Owned Shorts:** the factory uploads them as private only, and the operator flips them to public in Studio (M1b, P4). They share the factory's daily cap.
4. **Voices in published videos:** Kokoro-82M only. VoiceStudio (jbuz or a clone) is for tests and drafts only, so `VOICESTUDIO_OWN_VOICE` is not on the provenance allowlist.

Status: phases P0-P4 approved in direction. P0 (measurement only) started. P5 waits for the Mode B addendum.

Judge scores: CONTRACT-FIRST (design 1) = 46/60; SINGLE-OWNER PIPELINE (design 2) = 34/60; RISK AND MONETIZATION FIRST (design 3) = 38/60

## Two paths

This is an inference. No project file names a second path, and the evidence lanes' grep of project code, config and docs found no creator-tools, youtube-tools, mcp-hub, 9100 or 3900.

PATH A is the APEX-2027 Shorts factory in "C:\lab\crucial project" (HUNT -> PICK -> DOWNLOAD -> FACTORY -> PACKAGE -> UPLOAD -> TRACK, DECISIONS.md:37). It runs inside the fleet unified daemon (PID 36852, :8765, measured). It only ever produces Mode B clips of other creators' footage: daemon.py:513 and :541 hard-code MODE_B_TRANSFORMATIVE. Production is halted by an ADHOC use of COPYRIGHT_STRIKE_BREAKER (daemon.py:446-447).

PATH B is the creator toolkit built today: the <user-home>\creator-tools CLIs, the youtube-tools MCP behind the hub (servers.json:79-82: shared, serialize true, idleMs 300000), the youtube-toolkit skill, the VoiceStudio MCP (GUI-gated, SKILL.md:15) and Ollama. Path B ends with a manual publish in YouTube Studio (SKILL.md:34).

The operator should rule out these other readings: Mode A vs Mode B (DECISIONS.md:21); L2's structural track vs TTS track (DECISIONS.md:22); the Shorts core vs the 7-rig fleet; and the Jarvis control plane vs the hub/Claude control plane.

Under the main reading the paths work together in two directions. Direction 1 is allowed now: Path B makes owned originals, and Path A measures them and can upload them privately. Direction 2 is blocked until the operator decides D1, D2 and D7: Path B's Kokoro voice becomes Path A's narration layer.

## Target architecture

BASE: design 1 (contract-first), cut down and corrected. Grafts: the 'every publishable video is a job row' rule from design 2, applied minimally; the inherited-lease idea from design 2; the funnel and D7 findings from design 3.

BOUNDARY: the paths share no Python. The two venvs carry incompatible CUDA stacks. The project has torch 2.6.0+cu124 with CTranslate2 4.4 and cuDNN 8 (FOUNDATION-REPORT per lane). The toolkit has torch 2.11.0+cu128 with CTranslate2 4.9.1 and cuDNN 9 (creator-tools CHANGELOG.md:33-35, :47). They meet only through files, short-lived CLIs and the existing loopback status JSON. The daemon never calls MCP, and no MCP surface gets a publish tool (Blueprint :418-430 per lane).

OWNERSHIP:
- Path A owns the job record, the GPU lease table, the release gate, the outbox, the publisher (OAuth vault) and telemetry.
- Path B owns script writing (Claude + skill), the voice (Kokoro; VoiceStudio is interactive only) and the editing of owned Shorts (cut, reframe, captions, burn, music).

FLOW 1, owned Shorts (the only flow that may lead to money):
1. Claude and the skill write the script and arc.json (StoryArc apex.arc.v1).
2. The toolkit makes the Short.
3. The operator drops a bundle folder (short.mp4, .srt, .words.json, arc.json, provenance.json, publish_draft.json, thumbnail).
4. The operator runs 'runner intake-owned <dir> --assess-only'. Path A validates provenance and refuses any third-party origin before any write. It creates one jobs row and one identity edit_plans row, so the foreign keys hold (store.py:187, :199, :307). It measures the render with measure.py instruments, runs evaluate_release_gates with policy-driven lane applicability, and writes a PublishBundleV2 carrying the receipt.
5. Only in Phase 4, and only after operator approval: 'runner publish-owned <bundle>' calls the existing upload_bundle with privacy_status='private', no publishAt and notify_subscribers False (youtube_adapter.py:279-293). The creator flips the video to public in Studio, so the operator keeps a veto.

FLOW 2, the GPU: every CUDA job takes the single 'gpu0' lease through the existing GPULeaseManager. The toolkit takes it through a thin factory CLI around make_voiceover and make_captions. The other 5 tools run on the CPU (libx264 at mcp_server.py:150 and :163; stream copy at :187-188).

FLOW 3, visibility: Claude reads GET http://127.0.0.1:8765/api/status. This already exists and is read-only.

FLOW 4, BLOCKED until D1, D2 and D7: Path A fills TTSCommentarySpec (contracts.py:138-151). It runs the yt-tts CLI under its own job lease, passing the lease owner in an env var so the child does not take or drop the lease (acquire is re-entrant for the same owner, gpu_scheduler.py:263; release deletes by owner, :294-297). It writes an apex.voice.v1 receipt, and release_gate takes narration_sec from that receipt instead of the None at release_gate.py:719.

NOT CROSSING the boundary: hunter downloads never enter Path B. VoiceStudio is never in an unattended lane. Toolkit cut, reframe and music are not wired into factory renders. apex-fleet stays registered only in Jarvis.

In plain words. The big goal is for the toolkit you built today and the automatic clip factory to help each other without merging into one tangled program. The toolkit makes your own original Shorts. The factory measures them with its gates and, if you allow it, uploads them as private. The two take turns on the one graphics card. The factory's own clipping of other people's videos stays paused until you decide whether it continues. Proof: not measured; this is a design, and every phase below has a before/after test.

## Contracts

### M1 owned-bundle.v1 + 'runner intake-owned' (NEW CLI; reuses StoryArc, WordToken, measure.parse_srt, audit_packaging, evaluate_release_gates, PublishBundleV2)
- **Between:** Path B bundle folder -> Path A Zone 2 gate and Zone 3 outbox
- **Mechanism:** "C:\lab\crucial project\.venv\Scripts\python.exe" -m video_factory.ops.runner [--db <path>] intake-owned <abs dir> [--assess-only] [--jobs-root <dir>].

Order of steps:
1. Validate M2. Any THIRD_PARTY origin exits non-zero before any DB write.
2. Create a jobs row (JobCreate, local_only=True) and one edit_plans row: one identity segment [0, duration], rights_mode and contains_synthetic_media derived from provenance.
3. Measure short.mp4 with the existing measure.py instruments: freeze, activity bins, video and audio durations.
4. Map words.json {word,start,end,prob} (mcp_server.py:125-128) to WordToken. Parse the .srt with measure.parse_srt (measure.py:233). Load arc.json as StoryArc.
5. Run audit_packaging(third_party_source=False) (packaging_gate.py:94-107) and write the audit file that REL_PACKAGING requires (release_gate.py:509-511).
6. Run evaluate_release_gates and write a PublishBundleV2 with the release receipt (release_gate.py:148-152) under <jobs-root>\<job_id>\exports\pub_<job_id>_01\.
7. Call create_publication_outbox (store.py:972-990) only without --assess-only.
- **Payload:** The folder holds: short.mp4; <stem>.srt; <stem>.words.json; arc.json (apex.arc.v1); provenance.json (M2); a thumbnail (PublishBundle requires thumbnail_path, contracts.py:276); and publish_draft.json. publish_draft.json carries: title_a and title_b (at most 100 chars, no '<' or '>', contracts.py:246-255), description (at most 5000 UTF-8 bytes), tags, self_declared_made_for_kids (must be present, no default) and funnel_niche (a niche key in config\affiliate_offers.yaml, or 'none'). release_receipt is written only by Path A.
- **Why:** PublishBundle and its v2 receipt are already the Zone 2 -> Zone 3 contract, so no second publisher is needed. The jobs and edit_plans rows exist only so the publications foreign keys hold and the daily cap, telemetry and graduation can see owned uploads (store.py:187, :199, :307, :845-859). This fixes the 'ext_ bundle with no rows' gap in design 1. It is not a re-edit: owned Shorts never go through the factory's editing stages.

### M1b 'runner publish-owned' (NEW caller of the EXISTING upload_bundle and finalize_clean_soak)
- **Between:** Path A outbox -> YouTube (operator-run, Phase 4 only)
- **Mechanism:** Steps:
1. Refuse if OPERATOR_PAUSE_ALL_PUBLISHING is OPEN (M4).
2. Refuse unless release_receipt.verdict == PASS.
3. Call upload_bundle(bundle, bundle_root=job_dir, privacy_status='private', publish_at_iso=None, notify_subscribers=False) (youtube_adapter.py:279-293).
4. Call finalize_clean_soak(is_mode_b=False) (youtube_adapter.py:460-471).

The funnel footer uses the bundle's declared funnel_niche. 'none' or an unmapped value means no footer. This replaces the silent gta6_gaming fallback at youtube_adapter.py:153 with a policy-driven rule, and the Mode B consequence is measured.
- **Payload:** A PublishBundleV2 with a PASS receipt, plus the bundle's job folder.
- **Why:** upload_bundle already supports explicit private uploads and sends containsSyntheticMedia and selfDeclaredMadeForKids (youtube_adapter.py:301-305). Without the funnel fix, every owned Short would get unrelated affiliate links (:153, :188-199).

### M2 apex.provenance.v1 (NEW, small)
- **Between:** Path B -> Path A (input to M1)
- **Mechanism:** A Pydantic model next to contracts.py. The allowed-origin list lives in config (for example config\rights_origins.yaml), never in code.
- **Payload:** {schema_version, author, created_at, assets:[{role VIDEO|VOICE|MUSIC|SFX|IMAGE|TEXT, path, sha256, origin OWN_RECORDING|OWN_GAMEPLAY|KOKORO_82M|VOICESTUDIO_OWN_VOICE|YT_AUDIO_LIBRARY|THIRD_PARTY, licence, evidence (for example an Audio Library track id or a voice profile id), synthetic: bool, consent_ref (required for VOICESTUDIO_OWN_VOICE)}]}.

Derived rules:
- rights_mode = MODE_A_OWNED only if every origin is on the allowlist. Anything else is refused; an owned bundle never becomes Mode B.
- contains_synthetic_media = any(asset.synthetic).
- MUSIC must be YT_AUDIO_LIBRARY.
- RIG3_PROCEDURAL stays off the list until the CC0 licence mislabel is fixed (FLEET-AUDIT RIG3-F1 per lane).
- **Why:** The rights mode must come from evidence, not a flag: runner run-local-job has no rights input (runner.py:76-97), and all profiles default to Mode B. Disclosure becomes a consequence the code checks, not a convention. Provenance is still self-declared; no fingerprint cross-check is claimed (see rejected).

### M3 release-gate lane applicability (policy-driven; replaces 2 hard-coded branches)
- **Between:** config\editorial_policy.yaml -> video_factory\qc\release_gate.py
- **Mechanism:** Add an 'applies_to' key per gate in the policy. The gate code reads it instead of the literal 'if not third_party' branches at release_gate.py:236 and :483. Third-party-only gates: SRC_NOT_ELIGIBLE, REL_REUSED_RISK, ARC_IN_MASKED_SPAN, ARC_SOURCE_SELF_ID. A gate that does not apply records PASS with the note 'rule applies to third-party footage only' plus the provenance-derived rights mode. That is the existing convention (:237, :484).
- **Payload:** Policy key gates.<CODE>.applies_to: [MODE_B_TRANSFORMATIVE] or [ALL].
- **Why:** Without this, every owned Short fails as NOT_MEASURED on ARC_IN_MASKED_SPAN (:262-263) and ARC_SOURCE_SELF_ID (:287-288). It fixes the whole class (applicability as data), not one gate. All 7 golden negatives are Mode B, so the regression rule must still show 7 of 7 failing.

### M4 operator pause rows (NEW rows in the EXISTING circuit_breakers table)
- **Between:** Operator -> daemon production tick, intake-owned and publish-owned
- **Mechanism:** Rows OPERATOR_PAUSE_THIRD_PARTY and OPERATOR_PAUSE_ALL_PUBLISHING, set by 'runner pause|resume --scope'. They are checked next to the existing breaker check (daemon.py:446-447) and at the start of publish-owned.
- **Payload:** {name, state OPEN|CLOSED, reason, tripped_at, set_by}
- **Why:** It replaces the ADHOC use of COPYRIGHT_STRIKE_BREAKER as a pause switch (CHANGELOG.md:244-250 per lanes). Otherwise the owned lane would be blocked, or mislabelled, by a fake copyright state.

### M5 gpu.lease.v1 CLI (NEW thin CLI over the EXISTING GPULeaseManager)
- **Between:** youtube-tools children (make_voiceover, make_captions) <-> gpu_leases slot 'gpu0' in clip_jobs.sqlite3
- **Mechanism:** "C:\lab\crucial project\.venv\Scripts\python.exe" -m video_factory.ops.gpu_lease acquire|release|status --owner youtube-tools:<tool>:<pid> --model <name> --vram-mib <from config> --ttl-sec <from config> --wait-sec <from config>. It prints JSON and exits 0 when granted or 3 when denied.

<user-home>\creator-tools\scripts\mcp_server.py wraps only those two tools in try/finally when the env var APEX_GPU_LEASE_CMD is set on the hub entry. If the env var is set but the call fails, the tool fails closed with a ToolError that names the holder.

The CLI release must only delete the row. GPULeaseManager.release imports torch unconditionally (gpu_scheduler.py:163-170, :290); the child has already freed its memory on exit, so that import would only add cold-start time to every tool call.

For children that the factory itself spawns (M6), an inherited APEX_GPU_LEASE_OWNER means the child neither acquires nor releases.
- **Payload:** Row {lease_slot, owner, model_name, vram_budget_mib, mode, acquired_at, expires_at} (gpu_scheduler.py:267-274). A denial names the current owner and model.
- **Why:** Today the toolkit's CUDA children are invisible to the lease. It sees them only as lower nvidia-smi free VRAM plus a hard-coded 5500 MiB baseline (gpu_scheduler.py:223). One copy of the L7 admission logic stays in one venv. The TTL comes from the measured durations in config, not from the 3600 s JOB_TIMEOUT_S (mcp_server.py:26); a 1-hour stale row after a crash would block the factory.

### M6 apex.voice.v1 receipt + yt-tts producer (BLOCKED until D1, D2 and D7)
- **Between:** Path A L2 TTS track -> Path B Kokoro CLI
- **Mechanism:** Subprocess with the CLI path taken from config: --file script.txt -o <job>\voice\<plan>.wav --voice V --speed S (tts.py:13-22). It runs under the job's own lease with the inherited owner. Path A measures the WAV itself (ffprobe duration, sha256) and ignores the prose stdout line (tts.py:49).
- **Payload:** {schema_version, edit_plan_id, engine 'kokoro-82m', licence 'Apache-2.0', voice_id, speed, text_sha256, wav_path, wav_sha256, duration_sec (measured), synthetic true}
- **Why:** It fills the existing empty slot (contracts.py:142; Lock L2 at :217-219). It replaces narration_sec=None at release_gate.py:719. The CLI is used rather than MCP because the hub entry is serialize:true and idles out after 300 s (servers.json:80-82).

### M7 status.v1 (EXISTING, unchanged) + agent surface (EXISTING, unchanged)
- **Between:** Path A -> Claude and the skill; Claude -> youtube-tools and VoiceStudio
- **Mechanism:** GET http://127.0.0.1:8765/api/status (loopback, read-only, 405 on writes per lanes). Plus youtube-tools at 127.0.0.1:9100/youtube-tools and voicestudio at http://127.0.0.1:3900/mcp/, both registered in ~/.claude.json (verified this session).
- **Payload:** The status snapshot JSON; the 7 tools' file-in/file-out results.
- **Why:** No new code. Publishing stays absent from every MCP surface.

## Keep / replace / retire

| Item | Verdict | Reason |
|---|---|---|
| contracts.py v1 schemas, PublishBundleV2, StoryArc, release_gate + measure instruments | keep | These are the existing airlock and judge contracts. Changes are additive only (report 6.10). |
| PublishBundleV2.qc_receipt being required for owned bundles | replace | For toolkit output its fields would be constants (ocr 0, anti_slop True; service.py:953 shows that literal for factory output), which breaks release_gate.py:13. Make it optional when release_receipt is present. This is a schema decision for the operator. |
| Hard-coded 'if not third_party' branches (release_gate.py:236, :483) | replace | Policy-driven applicability (M3), which also covers ARC_IN_MASKED_SPAN and ARC_SOURCE_SELF_ID. |
| Funnel niche fallback to gta6_gaming (youtube_adapter.py:153) | replace | The niche must be declared. An undetected or unmapped niche gets no footer. The FTC line is today added only when gear links exist (:208-209). |
| COPYRIGHT_STRIKE_BREAKER used as the pause switch | replace | Use M4 rows. Migrate the current state only with operator approval, setting the new pause before resetting the breaker so production does not resume in between. |
| Stages with no handling of GPULeaseDeniedError (service.py:648-994 per lane) | replace | Prerequisite for M5. Once a second lease user exists, a denial must end in a bounded wait and then a terminal FAILED with GPU_LEASE_DENIED, not a stranded job. |
| runner run-local-job without a jobs root (runner.py:78; service.py:84) | replace | Add --jobs-root so every gate test on a copied DB also writes into a scratch jobs root, not the live jobs\ that the golden replay reads. |
| 5500 MiB baseline literal (gpu_scheduler.py:223) | replace | Move it to a config value measured as a total memory.used delta. Per-process attribution is not available under WDDM (measured). |
| GPULeaseManager + gpu_leases table | keep | It becomes the single arbiter for both paths through M5. |
| youtube-tools 7 tools behind the hub; yt-tts and yt-captions CLIs | keep | Measured working through the hub (creator-tools CHANGELOG.md:58). The only change is the lease wrap on 2 tools. |
| Factory in-process ASR (faster-whisper large-v3-turbo) | keep | It feeds the cached, resumable timeline. The duplicate model load is handled by the lease, not by merging venvs. |
| cut_silence, reframe_vertical, add_music wired into factory renders | retire | Do not wire them. Audio-only cutting conflicts with arc_edit's rule that silent work on screen is content (arc_edit.py:147-148 per lane). A centre crop breaks picture_correlations, which only rebuilds the factory's own layouts (measure.py:29, :436-471). Music on third-party clips is not an original layer. All three stay inside Path B. |
| VoiceStudio in any unattended lane | retire | It is GUI-gated (SKILL.md:15; creator-tools CHANGELOG.md:6) and AGPL-3.0, and the licence of its output is not determined. Interactive use only. |
| intake-owned / publish-owned CLIs, apex.provenance.v1, gpu_lease CLI, OPERATOR_PAUSE rows, runner --jobs-root | new | The minimum set of mechanisms for Flow 1 and Flow 2. |
| apex.voice.v1 + yt-tts adapter | new | Contract defined now. Build is blocked by D1, D2 and D7. |

## GPU and runtime

HARDWARE: one RTX 3080 Ti Laptop, 16384 MiB. Measured this session: memory.used 4458 MiB in total, driver model WDDM, with the VoiceStudio backend (PID 1992) and Ollama running. Per-process used_gpu_memory is [N/A] for every process, so tenants can only be measured as total-memory deltas in controlled one-at-a-time runs.

KNOWN TENANT NUMBERS:
- Factory ASR: peak 3,464 MiB (CHANGELOG.md:44, per lanes).
- qwen3-vl:4b: about 3.6 GB at 100% GPU (PROGRESS-NOTES-BUILD per lane).
- Kokoro, toolkit whisper, factory NVENC and VoiceStudio idle or generating: not measured.

LEASE POLICY (unchanged): ACTIVE_DESKTOP caps at 9216 MiB, BURST_WINDOW at 14500 MiB (gpu_scheduler.py:215-226). The lease is one slot and fail-fast (:228-284).

TOOLKIT LEASES: only make_voiceover and make_captions take the lease. The other 5 tools are CPU (mcp_server.py:150, :163, :187-188). TTL and wait come from config, based on measured durations (SKILL.md:16 says captions take about 10 s; Kokoro has a 15-40 s cold start, creator-tools CHANGELOG.md:58). A denial is a visible ToolError, not a silent queue, because the hub already serializes. The CLI release deletes the row without importing torch.

TENANTS THAT CANNOT LEASE: VoiceStudio is a third-party AGPL app, and Ollama clients outside the factory cannot take the lease either. Both stay visible only as total VRAM. The factory's keep_alive=0 unload (gpu_scheduler.py:145-160, :289) also evicts the same model for interactive users. That is accepted and documented in the skill.

CURRENT CONTENTION RISK: low but not zero. Shorts production is halted, rig3 is burst-only, and rig LLM calls already bypass the lease (FC-7 per lane). The lease must be in place before Path A production resumes.

PROCESS LIFECYCLE:
- Path A stays the 24x7 unified daemon under its existing launchers. It is not moved under owner.py.
- Path B stays on demand: the hub starts youtube-tools on first use and reaps it after 300 s idle.
- VoiceStudio exists only while its GUI is open. Its backend has been listening on 3900 since 21:40:13; GET /health returned 200 this session.
- intake-owned, publish-owned and gpu_lease are short-lived CLIs that exit when their step is done. There is no new service and no new port.
- The only hub change is the env var on the youtube-tools entry plus a restart through ops\run\command.json (creator-tools CHANGELOG.md:63). That restart restarts every hub-owned service (owner.py:222-227).

## Policy guardrails

1. THE CORE CONFLICT IS SURFACED, NOT RESOLVED. The toolkit's rule is 'Never download other creators' videos for reuse' (SKILL.md:39). D3 makes automatic yt-dlp acquisition a locked decision (DECISIONS.md:37), and all 7 live clips measure as re-cuts (report:13-20). Only owned provenance (Flow 1) can lead to a monetizable upload. The toolkit is never used to raise Mode B output, and Flow 4 stays blocked until the operator decides D7 (whether Mode B continues), D1 (how much transformation) and D2 (whether TTS may count as the original layer).

2. REUSED AND INAUTHENTIC CONTENT. This is measured on the render. Owned bundles skip only the third-party-only gates, and only because provenance says so (M3). Every other gate still runs: arc, first signal, end at payoff, dead air, freeze, caption stale, words dropped, A/V tail, packaging, template. Owned uploads count against the same daily cap (store.py:845-859). The report's 1/day cap until 10 clips are evaluated stands (report:343-350 per lane).

3. AI DISCLOSURE. contains_synthetic_media = any(asset.synthetic) from provenance. That is stricter than the skill's 'if realistically AI-made' (SKILL.md:34), and deliberately so. upload_bundle sends it (youtube_adapter.py:304). Lock L2 still covers EditPlanV2 (contracts.py:217-219).

4. VOICES. Kokoro-82M is Apache-2.0 (tts.py:3). VoiceStudio may be used only for the operator's own designed voice ('jbuz', SKILL.md:15) with a consent_ref. Cloning anyone else is not an allowed origin. Whether VoiceStudio output may be published at all is an open question.

5. MUSIC. YouTube Audio Library only (SKILL.md:33), recorded with its track identity. No music layer on third-party clips. Loudness is measured against the factory QC window (-14 LUFS ±4.5 LU, inspector.py:248-261 per lane) and the result is reported, not silently corrected. add_music does no loudness normalization (mcp_server.py:187-188).

6. PACKAGING. Owned bundles are audited with third_party_source=False (packaging_gate.py:94-107). The transcript-echo rule still applies (:114-116). self_declared_made_for_kids must be stated explicitly. The funnel footer appears only for a declared niche (M1b).

7. PUBLISHING CONTROL. Uploads are private only, with no publishAt and notify_subscribers False. The creator's own flip to public is the veto, in the spirit of the report's D3 recommendation (report:415). OPERATOR_PAUSE_ALL_PUBLISHING blocks it. The OAuth vault is used only by operator-run Path A processes. No publish tool on any MCP surface.

8. LICENCE BOUNDARY. AGPL VoiceStudio is reached only over HTTP or process boundaries, never imported or bundled.

## Phases

### P0: decisions, baseline, measurements (no behaviour change)

1. The operator answers the user questions and decision D5: a git baseline or a snapshot of clip_jobs.sqlite3 taken with the daemon stopped (report:417, :422).
2. Re-run the unit suite and record the OK count. CHANGELOG.md:258 claims 296 (per lanes); no lane re-ran it.
3. Record the golden replay baseline: 7 of 7 negatives failing on their primary code (shadow_release_replay.json:298-303 per lanes).
4. Measure VRAM as total memory.used deltas (nvidia-smi --query-gpu=memory.used -lms 200), one tenant at a time: idle; VoiceStudio idle; VoiceStudio generate_speech; make_voiceover; make_captions on the 19-word clip.
5. Check VoiceStudio reconnect with `claude mcp get voicestudio` while the app is open.
6. Write CHANGELOG entries in all three trees.

**Gate:** Before: VRAM for Kokoro, toolkit whisper and VoiceStudio is 'not measured'. After: 4 measured peak deltas with timestamps, plus the 4458 MiB idle-with-VoiceStudio reference re-measured. Unit OK count and replay 7/7 are recorded. VoiceStudio reports Connected and /health returns 200.

### P1: Path A prerequisites (operator pause, lease denial reaches a terminal state, isolated test root)

1. Add the M4 rows and the runner pause|resume command, checked next to daemon.py:446-447. Migrate the ADHOC breaker only with approval, setting the pause before resetting the breaker.
2. Make stages catch GPULeaseDeniedError: bounded wait from config, then FAILED with GPU_LEASE_DENIED.
3. Add runner --jobs-root.

**Gate:** All on a DB copy with a scratch jobs root.
(a) With the breaker CLOSED and the pause OPEN, `daemon --once --dry-run --dashboard-port 0` returns the new halt code. Before, there is no pause row.
(b) Hold gpu0 as 'gate:holder', then run run-local-job with --enable-vlm. Before: the job is stuck in a non-terminal status (expected REVIEWING; measure it). After: FAILED with GPU_LEASE_DENIED, or COMPLETED if the holder releases within the wait.
(c) The file count of live jobs\ is unchanged by the test (before the fix, it grows).
(d) Unit OK count is not lower; replay still shows 7/7.

### P2: shared GPU lease (M5)

1. Add video_factory\ops\gpu_lease.py, with a release that only deletes the row.
2. Wrap make_voiceover and make_captions in mcp_server.py.
3. Set the env var on the youtube-tools entry in servers.json and restart the hub.
4. Note GPU-busy behaviour in the skill.
5. Write CHANGELOG entries in all three trees.

**Gate:** (a) Before: with a factory lease held, make_captions through the hub runs anyway, and gpu_leases shows only the factory owner. After: it returns a ToolError naming the holder within wait_sec.
(b) Idle case: during the call gpu_leases shows owner youtube-tools:make_captions; afterwards it has 0 rows; the output is 19/19 words, the same as creator-tools CHANGELOG.md:55.
(c) Added wall time per call, in ms, before vs after.
(d) No lease-CLI python process is left running after the call.

### P3: owned bundles judged in shadow (M1 --assess-only, M2, M3)

1. Add intake-owned --assess-only and the provenance model.
2. Add the policy applies_to key and the gate code that reads it.
3. Make one real owned Short with the toolkit pipeline, plus arc.json and provenance.json.

**Gate:** (a) The golden replay still shows 7/7 failing on their primary code, with render sha256 unchanged.
(b) Before: a toolkit Short has no receipt. After: a receipt in which every gate is PASS or FAIL with values. NOT_MEASURED = 0 is the target; any remaining NOT_MEASURED gate is named with its missing input.
(c) Negative test: the same bundle with one THIRD_PARTY asset exits non-zero, and the jobs, edit_plans and publications row counts are unchanged.
(d) Loudness is reported against the -14 LUFS / ±4.5 LU window.
(e) All writes stay in the scratch DB and jobs root.

### P4: private upload of owned Shorts (M1b), only after the operator approves

1. The operator decides that the owned lane may upload, and on qc_receipt optionality.
2. Run intake-owned without --assess-only.
3. Run publish-owned, private.
4. Make the declared-funnel change, with a sweep of the effect on Mode B bundles.

**Gate:** (a) Before: publications has 7 rows and the videos_insert count is recorded. After: exactly 1 new private row with remote_video_id set and processing_status NOT NULL, and videos_insert +1.
(b) Three negative runs (receipt FAIL, pause OPEN, THIRD_PARTY provenance) make 0 API calls and leave the quota ledger unchanged.
(c) The operator reads in Studio: private, and 'Altered or synthetic content' matches the flag.
(d) Replay of enrich_description_with_funnel: funnel_niche 'none' adds 0 lines. The 7 existing Mode B bundles' footers are listed before and after.

### P5: Kokoro narration as the Mode B original layer (M6). BLOCKED until D1, D2 and D7

1. Add the config key for the yt-tts command.
2. Add the voice adapter under an inherited lease.
3. Add the narration mix in the compositor before its single loudnorm.
4. Make release_gate read narration_sec from the receipt.
5. Add the editorial_policy mode narration: off|shadow|enforce, starting at shadow.

**Gate:** (a) On a copy of one golden job, REL_REUSED_RISK goes from NOT_MEASURED to a measured PASS or FAIL, with original_layer_share reported.
(b) Lock L2 still raises ValueError when TTS is on and contains_synthetic_media is false.
(c) Replay still shows 7/7.

## Risks and open questions

- USER ITEM 1, VoiceStudio MCP 'cannot connect'. Measured this session:
- 127.0.0.1:3900 is listening, owned by PID 1992, which started 2026-12-03T21:40:13+02:00.
- GET /health returns 200.
- ~/.claude.json registers voicestudio as type http, URL http://127.0.0.1:3900/mcp/, with headers.
- The user env var OMNIVOICE_MCP_OUTPUT_MODE reads 'files'.
The root cause on record is that the MCP answers only while the app is open (ECONNREFUSED otherwise, creator-tools CHANGELOG.md:6). The backend was restarted at about 21:40 to apply files mode (CHANGELOG.md:15). Inference, not measured in the user's own session: a Claude session that connected or failed before 21:40 must reconnect through /mcp. The app must stay open for the MCP to exist.
- The two-path interpretation is an inference. See the user questions.
- The task context says the skill holds Feb-2027 YPP thresholds. The SKILL.md that was read (43 lines) contains no thresholds. Not found, not assumed.
- Owned provenance is self-declared. No instrument can detect third-party footage in an owned render; that would need a new fingerprint-search instrument, which is not designed here. A false declaration skips the third-party-only gates.
- The owned lane shares the per-platform daily cap with Mode B (store.py:845-859). Whether caps should be kept per lane is not decided.
- Custom thumbnails returned HTTP 403 on every upload so far (daemon-stderr.log per lanes), yet PublishBundle still requires thumbnail_path (contracts.py:276).
- Ollama listens on '::' port 11434 (measured), against D2's 'loopback binding only' (DECISIONS.md:7). Both paths share it.
- Lease contention on SQLite: the toolkit lease CLI writes to the live clip_jobs.sqlite3 while the daemon runs (busy_timeout 5000, store.py:308). Lock wait times are not measured; P2 adds them.
- Graceful stop of the unified daemon never works (FC-1 per lane), so a restart while a factory lease is held leaves the row until its TTL expires.
- The audit_packaging transcript-echo rule (packaging_gate.py:114-116) may fail owned titles that repeat the creator's own script unless a niche anchor is present. Calibrate this in P3.

## Rejected ideas

- **Move supervision of the unified daemon under a second owner.py instance rooted at the project** (design 2): It is outside the collaboration scope. owner.py stops services with a hard TerminateJobObject (owner.py:129-134), which is the same mid-render hard kill as FC-1. It creates ops\run under --root (owner.py:199-200). Whether it works with DPAPI under that account is unverified.
- **Per-process VRAM accounting with nvidia-smi --query-compute-apps to replace the 5500 MiB baseline** (design 2): Measured this session: [N/A] for every process under WDDM. Use total memory.used deltas instead.
- **Route owned toolkit material through the factory's own ASR, reframe, captions and audio stages ('raw first')** (design 2): Those stages measured 0 of 7 on the hook, payoff and end rules (report:13-20), and the toolkit already makes the edit. The owned lane only needs the factory's measurement and publishing.
- **handoff_to_factory and factory_status MCP tools on youtube-tools** (design 2): Status is already served at :8765/api/status. A write tool into Path A's inbox, callable from every Claude session, widens the surface for no gain over an operator-run CLI.
- **Port the toolkit caption chunker and the music_bed layer into the compositor as part of this work** (design 2 (caption merge also in design 1)): This is a valid factory fix for N6's 15.91 s stale caption, but it is a separate factory track. The collaboration does not need it.
- **P1 owner hardening: 16-run fault injection, transition graph, daemon mutex** (design 2): These are real defects, but a separate hardening track. Only the lease-denial terminal state is required by the shared lease, and it is kept.
- **MON_PROVENANCE_CROSSCHECK through measure.audio_correlations against media\inbox and download-archive** (design 3): The instrument needs a known aligned source span (measure.py:388-421). The archive holds ids only, and inbox media are purged after 24 h. This needs a new fingerprint instrument.
- **Seven new MON_* gates (script uniqueness, kids risk, cadence, funnel disclosure, and others)** (design 3): Each brings uncalibrated priors and more scope. Kept only as provenance-derived disclosure, music-origin validation and the declared-funnel rule.
- **P7: retire Mode B, the daemon MODE_B literal and rig1 inside this design** (design 3): That depends on the operator's D7 answer. It is listed as a question, not built.
- **A 3600 s lease TTL for toolkit jobs** (design 1): A crash would block the factory for up to 1 h. Use measured durations from config, with release in finally.
- **Phase 6: owned long-form intake into the clipper (run-local-job --provenance)** (design 1): Not needed for collaboration, and it relies on the factory editing quality that measured 0/7.
- **Separate C3 (arc) and C4 (captions) contracts, and a copy into jobs\ext_<sha12> with no job or plan rows** (design 1): C3 and C4 are folded into the M1 bundle. The ext_ layout without rows breaks the publications foreign key and the UPDATE-only upload (store.py:187, :199, :307; youtube_adapter.py:356-373).
- **Use rig3 procedural audio as an allowed music origin now** (design 3): The CC0 licence mislabel and loop-loudness defects are not fixed (FLEET-AUDIT RIG3-F1, :401-405 per lane). It stays off the allowlist.

## Questions for the operator

1. By 'the two paths', do you mean the automatic clip factory in C:\lab\crucial project versus the creator toolkit built today (the design assumes this)? Or Mode A (your own videos) versus Mode B (other people's videos) inside the factory? Or the Shorts core versus the 7-rig fleet? Or Jarvis versus the MCP hub and Claude?
2. Should the factory keep downloading and re-cutting other creators' videos (Mode B, DECISIONS.md D3), when your own toolkit rule says 'Never download other creators' videos for reuse' (SKILL.md:39) and all 7 live clips measure as re-cuts? If yes, may the Kokoro voice count as the original commentary layer (report D1/D2)?
3. For Shorts made with the toolkit: may the factory upload them for you as private, so you only flip them to public in Studio, or will you keep uploading by hand in Studio as the skill says? If the factory uploads them, should they share its daily cap? And may the bundle schema drop the old QC receipt when a release-gate receipt exists?
4. May your VoiceStudio voice ('jbuz', designed), or a clone of your own voice, appear in published videos? VoiceStudio is AGPL-3.0, and none of the files read settle the licence of its generated audio.

## Evidence cited

- <user-home>\.claude\skills\youtube-toolkit\SKILL.md:14-16, :26, :28-34, :36-42 (read in full this session, 43 lines)
- <user-home>\creator-tools\CHANGELOG.md:5-22 (VoiceStudio root cause, files mode applied, pid 32088 -> 1992), :33-36, :47-49, :55-58, :63 (read in full)
- <user-home>\creator-tools\scripts\mcp_server.py:1-7, :26, :55-69, :91-102, :105-128, :143-189 (read in full)
- <user-home>\creator-tools\scripts\tts.py:3, :13-22, :33-34, :48-49 (read in full)
- C:\lab\mcp-hub\servers.json:79-82 (youtube-tools: shared, serialize true, idleMs 300000; env not printed)
- C:\lab\mcp-hub\owner.py:1-7, :26-28, :59-83, :129-134, :193-232 (read)
- ~/.claude.json:5340-5347 (youtube-tools http 9100; voicestudio http 3900/mcp/ with headers; header values not printed)
- C:\lab\crucial project\video_factory\qc\release_gate.py:13, :148-160, :165-190, :216-530, :719
- C:\lab\crucial project\video_factory\publisher\youtube_adapter.py:125-221 (funnel, gta6 fallback :153), :263-381 (upload_bundle UPDATE-only :356-373), :460-471
- C:\lab\crucial project\video_factory\store.py:187, :196-213, :299-316 (foreign_keys ON :307), :845-859, :972-990
- C:\lab\crucial project\video_factory\ops\runner.py:1-120 (read in full; no rights_mode or jobs_root passed)
- C:\lab\crucial project\video_factory\service.py:84, :102-124, :572-592, :928-994
- C:\lab\crucial project\video_factory\ops\daemon.py:446-447, :513, :539, :541, :564, :573 (grep)
- C:\lab\crucial project\video_factory\editorial\board.py:605, :612 (grep)
- C:\lab\crucial project\video_factory\contracts.py:136-287
- C:\lab\crucial project\video_factory\gpu_scheduler.py:140-320
- C:\lab\crucial project\video_factory\qc\measure.py:29, :233, :380-436
- C:\lab\crucial project\video_factory\editorial\packaging_gate.py:90-117
- C:\lab\crucial project\DECISIONS.md:1-44 (read in full)
- C:\lab\crucial project\YOUTUBE_PIPELINE_MEASURED_DESIGN_REPORT_2026-12-03.md:405-489
- Measured this session, read-only: listeners 3900 (PID 1992), 8765 (PID 36852), 9100 (PID 25632), 9105 (PID 35196), :: 11434 (PID 26992); PID 1992 start 21:40:13+02:00; GET 127.0.0.1:3900/health 200; nvidia-smi compute-apps used memory [N/A] for every process, driver WDDM, memory.used 4458/16384 MiB; user env OMNIVOICE_MCP_OUTPUT_MODE=files
- Lane evidence used without re-reading here (marked 'per lane' where cited): CHANGELOG.md:44, :244-250, :258; FLEET-AUDIT FC-1, FC-3, FC-7, RIG3-F1; arc_edit.py:147-148; inspector.py:248-261; service.py:648-994 (no denial handling)

## Unsupported claims the judge found in the three candidate designs

### CONTRACT-FIRST (design 1): the two paths stay separate and meet at 9 small file/CLI/HTTP contracts
- It says VoiceStudio returns WAV audio as base64 into the agent context and that the files-mode fix still waits for the operator's OK (it cites <user-home>\creator-tools\CHANGELOG.md:13 and SKILL.md:15). The files contradict this. CHANGELOG.md:14-19 records the fix as approved and applied, with the backend restarted (pid 32088 -> 1992). SKILL.md:15 says 'Files mode is on'. The user env var OMNIVOICE_MCP_OUTPUT_MODE reads 'files' (measured this session).
- Its line numbers for <user-home>\creator-tools\CHANGELOG.md (:38, :42-50, :46) do not match the file. The stack is at :33-35 and :47; the measurements are at :55-58. The facts are right, the line numbers are not.
- Phase 3 sets a target of 'NOT_MEASURED = 0 for the gates that apply to Mode A'. The code cannot reach that. ARC_IN_MASKED_SPAN (release_gate.py:262-263) and ARC_SOURCE_SELF_ID (release_gate.py:287-288) return NOT_MEASURED when there are no masks and no source facts, and neither has a rights-mode exemption. Only SRC_NOT_ELIGIBLE (:236) and REL_REUSED_RISK (:483) have one. So an owned Short fails on those two gates.
- The Phase 4 flow (copy into jobs\ext_<sha12>, call upload_bundle, write a publications row) breaks against the schema. upload_bundle only UPDATEs an existing publications row (youtube_adapter.py:356-373). publications.edit_plan_id REFERENCES edit_plans (store.py:199) with foreign keys ON (store.py:307), and edit_plans.job_id is NOT NULL REFERENCES jobs (store.py:187). Without real jobs and edit_plans rows the upload would not show up in the cap, telemetry or graduation. To its credit, the design admits it did not read the DDL.
- It misses that upload_bundle always appends the affiliate funnel footer (youtube_adapter.py:309-314). When no niche is detected it falls back to the gta6_gaming offer (:153), so an owned Short would go out with unrelated GTA-6 product links.
- The Phase 1 gate (b), 'runner --db <copy> run-local-job', is not isolated. runner.py:78 builds VideoFactoryService with no jobs_root, so job folders land in the live PROJECT_ROOT\jobs (service.py:84) even with a copied database. That pollutes the jobs root the golden replay reads.

### SINGLE-OWNER PIPELINE (design 2): VideoFactoryService owns every publishable job; the toolkit becomes a child-process capability plus a workbench
- It plans to measure VRAM per process with nvidia-smi --query-compute-apps, for the P0 tenant table and to replace the 5500 MiB baseline. Measured this session: used_gpu_memory is [N/A] for every process, including the VoiceStudio backend PID 1992, and the driver model is WDDM. That approach cannot work on this PC. Only the total memory.used is reported (4458 MiB of 16384 MiB at the time of the query).
- It says made_for_kids is 'hard-coded False (service.py:956)'. service.py:956 reads profile.self_declared_made_for_kids; the False lives in the profiles (per the core lane), not in service.py.
- It says the claim 'a claimed Short over 1 minute is blocked' appears only in the toolkit docstring (mcp_server.py:172). It also appears in SKILL.md:33.
- It contradicts itself. The 'UNCHANGED' section says Ollama stays on loopback 11434, but its own measurement shows a '::' bind. Re-measured this session: :: 11434, PID 26992.
- Its 'raw first' Flow A re-edits owned material with the factory's own ASR, reframe and caption stages. No measurement supports that those stages improve owned material. The only measurement of them is the audit where 0 of 7 clips passed (YOUTUBE_PIPELINE_MEASURED_DESIGN_REPORT_2026-12-03.md:13-20).

### RISK AND MONETIZATION FIRST (design 3): one egress, a fail-closed Monetization Release Gate, owned Lane O as the money lane
- Its MON_PROVENANCE_CROSSCHECK would run the existing measure.audio_correlations between the Lane O render and every source in media\inbox and state\download-archive.txt. That instrument compares each rendered segment against the same, already-known span of one source, with only a small lag search (measure.py:388-421). download-archive.txt holds 7 video ids, not media (fleet-jarvis lane), and inbox MP4s older than 24 h are purged (gc_and_breakers, pipeline lane). The check would need a new fingerprint-search instrument, and its P2 gate vector (b) depends on it.
- It says '127.0.0.1:3900 LISTENING (PID 19664)'. That is stale. Re-measured this session, the owner is PID 1992, started 2026-12-03T21:40:13+02:00, after the restart recorded in creator-tools CHANGELOG.md:15.
- It treats base64 audio output from VoiceStudio as a live hazard. Files mode is already on (SKILL.md:15; user env var measured as 'files').
- For P4 (publications 7 -> 8 via intake-finished), it never says that the intake creates the jobs and edit_plans rows the publications foreign key requires (store.py:187, :199, :307). upload_bundle only updates an existing row (youtube_adapter.py:356-373).
