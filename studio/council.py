"""Pluggable Multi-Model CLI Writers' Room & 3-Seat Pairwise Council (`studio/council.py`).

Orchestrates 3 competing writer slots and a 3-Seat Borda/Veto Showrunner Council
(`scroller`, `physics`, `human_ear`) across two configurable model pools (`primary` and
`secondary`) with automatic quota-aware pool failover and interactive account rotation.

Local CLI binary paths, CLI flags, and model identifiers are loaded at runtime from an
optional gitignored `.council.local.json` profile (or `STUDIO_COUNCIL_CONFIG` /
`STUDIO_COUNCIL_BIN` environment variables) so proprietary local CLI profiles are never
hardcoded in version control.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
MIN_POOL_QUOTA = 0.04
QUOTA_ERR_RE = re.compile(
    r"(?:429|quota|resource_exhausted|rate[ _-]?limit|limit[ _-]?exceeded|insufficient[ _-]?quota)",
    re.I,
)

DEFAULT_PROFILE: dict[str, Any] = {
    "cli_bin": "llm-council",
    "win_default_rel": "",
    "status_args": ["auth", "status"],
    "logout_args": ["auth", "logout"],
    "login_args": ["auth", "login"],
    "no_browser_flag": "--no-browser",
    "usage_args": ["usage", "--json"],
    "cleanup_args": [],
    "exec_flags": ["--sandbox", "--output-format", "json"],
    "timeout_flag": "--timeout",
    "prompt_prefix_flag": "-p=",
    "add_dir_flag": "--add-dir",
    "headless_system": (
        "Headless JSON worker mode: do NOT invoke external tools or read unrelated files; "
        "return strictly the requested raw JSON object."
    ),
    "primary_group_hint": "primary",
    "secondary_group_hint": "secondary",
    "api_key_envs": ["COUNCIL_FALLBACK_API_KEY", "GEMINI_API_KEY"],
    "adc_env": "COUNCIL_ADC_AUTH",
    "models": {
        "primary_strong_med": ["pool-a-reasoner-medium", "medium"],
        "primary_strong_high": ["pool-a-reasoner-high", "high"],
        "primary_strong_max": ["pool-a-reasoner-max", "xhigh"],
        "primary_fast_med": ["pool-a-fast-medium", "medium"],
        "primary_fast_high": ["pool-a-fast-high", "high"],
        "primary_fast_max": ["pool-a-fast-max", "xhigh"],
        "primary_alt_high": ["pool-a-alt-high", "high"],
        "secondary_strong_med": ["pool-b-opus-medium", "medium"],
        "secondary_strong_high": ["pool-b-opus-high", "high"],
        "secondary_fast_med": ["pool-b-sonnet-medium", "medium"],
        "secondary_fast_high": ["pool-b-sonnet-high", "high"],
    },
}


def load_council_profile() -> dict[str, Any]:
    """Load local council CLI profile from `STUDIO_COUNCIL_CONFIG` or gitignored `.council.local.json`."""
    prof = json.loads(json.dumps(DEFAULT_PROFILE))
    cfg_env = os.environ.get("STUDIO_COUNCIL_CONFIG", "").strip()
    cfg_path = Path(cfg_env) if cfg_env else (ROOT / ".council.local.json")
    if cfg_path.is_file():
        try:
            override = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(override, dict):
                models_ov = override.get("models")
                for k, v in override.items():
                    if k != "models":
                        prof[k] = v
                if isinstance(models_ov, dict):
                    prof["models"].update(models_ov)
        except Exception:
            pass
    return prof


def _kill_process_tree(pid: int) -> None:
    if pid <= 0:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass


def find_cli_bin(profile: dict[str, Any] | None = None) -> str:
    prof = profile or load_council_profile()
    env_bin = os.environ.get("STUDIO_COUNCIL_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    cli_name = str(prof.get("cli_bin") or "llm-council")
    which_bin = shutil.which(cli_name)
    if which_bin:
        return which_bin
    rel = str(prof.get("win_default_rel") or "").strip()
    if rel:
        cand = Path.home() / Path(rel)
        if cand.is_file():
            return str(cand)
    return cli_name


def _read_dotenv() -> dict[str, str]:
    out: dict[str, str] = {}
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return out
    for raw in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def resolve_fallback_api_key(profile: dict[str, Any] | None = None) -> str | None:
    prof = profile or load_council_profile()
    dotenv = _read_dotenv()
    for key_name in prof.get("api_key_envs") or ("COUNCIL_FALLBACK_API_KEY", "GEMINI_API_KEY"):
        val = (os.environ.get(str(key_name)) or dotenv.get(str(key_name)) or "").strip()
        if val:
            return val
    return None


def auth_status(cli_bin: str | None = None, *, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inspect active council CLI account & two-pool quota fractions."""
    prof = profile or load_council_profile()
    exe = cli_bin or find_cli_bin(prof)
    api_key = resolve_fallback_api_key(prof)
    adc_var = str(prof.get("adc_env") or "COUNCIL_ADC_AUTH")
    adc_auth = (os.environ.get(adc_var) or _read_dotenv().get(adc_var) or "").lower() == "true"

    if not shutil.which(exe) and not Path(exe).is_file():
        return {
            "ok": bool(api_key),
            "cli_installed": False,
            "signed_in": False,
            "account": None,
            "primary_remaining": 0.0,
            "secondary_remaining": 0.0,
            "has_api_key": bool(api_key),
            "adc_auth": adc_auth,
            "groups": [],
        }

    st_args = [exe, *(prof.get("status_args") or ["auth", "status"])]
    st = subprocess.run(st_args, capture_output=True, timeout=20, check=False)
    st_txt = (st.stdout.decode("utf-8", "replace") + "\n" + st.stderr.decode("utf-8", "replace")).strip()
    signed_in = st.returncode == 0
    m_acc = re.search(r"Signed in as\s+([^\s(]+)", st_txt)
    account = m_acc.group(1) if m_acc else ("signed_in" if signed_in else None)

    prim_rem = 0.0
    sec_rem = 0.0
    groups_summary: list[dict[str, Any]] = []
    usage_args = prof.get("usage_args") or []
    p_hint = str(prof.get("primary_group_hint") or "primary").lower()
    s_hint = str(prof.get("secondary_group_hint") or "secondary").lower()
    if signed_in and usage_args:
        us = subprocess.run([exe, *usage_args], capture_output=True, timeout=25, check=False)
        if us.returncode == 0:
            try:
                udoc = json.loads(us.stdout.decode("utf-8", "replace"))
                groups = (((udoc.get("command") or {}).get("data") or {}).get("groups")) or udoc.get("groups") or []
                p_fracs: list[float] = []
                s_fracs: list[float] = []
                for g in groups:
                    g_name = str(g.get("name") or "")
                    buckets = []
                    for b in (g.get("buckets") or []):
                        frac = float(b.get("remaining_fraction", 0.0))
                        buckets.append(
                            {
                                "id": b.get("id"),
                                "window": b.get("window"),
                                "remaining_pct": round(frac * 100.0, 1),
                                "reset_time": b.get("reset_time"),
                            }
                        )
                        bid_low = str(b.get("id") or "").lower()
                        gn_low = g_name.lower()
                        if p_hint in bid_low or p_hint in gn_low:
                            p_fracs.append(frac)
                        elif s_hint in bid_low or s_hint in gn_low or "3p" in bid_low:
                            s_fracs.append(frac)
                    groups_summary.append({"name": g_name, "buckets": buckets})
                prim_rem = min(p_fracs) if p_fracs else 0.5
                sec_rem = min(s_fracs) if s_fracs else 0.5
            except Exception:
                prim_rem = 0.5
                sec_rem = 0.5
    elif signed_in:
        prim_rem, sec_rem = 0.5, 0.5

    return {
        "ok": signed_in or bool(api_key) or adc_auth,
        "cli_installed": True,
        "signed_in": signed_in,
        "status_line": st_txt.splitlines()[0] if st_txt else "",
        "account": account,
        "primary_remaining": round(prim_rem, 4),
        "secondary_remaining": round(sec_rem, 4),
        "has_api_key": bool(api_key),
        "adc_auth": adc_auth,
        "groups": groups_summary,
    }


def switch_account(*, no_browser: bool = False, cli_bin: str | None = None, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sign out of a quota-exhausted council CLI account and trigger interactive sign-in."""
    prof = profile or load_council_profile()
    exe = cli_bin or find_cli_bin(prof)
    logout_args = prof.get("logout_args") or []
    if logout_args:
        subprocess.run([exe, *logout_args], check=False)
    login_cmd = [exe, *(prof.get("login_args") or ["login"])]
    nb_flag = str(prof.get("no_browser_flag") or "--no-browser")
    if no_browser and nb_flag:
        login_cmd.append(nb_flag)
    rc = subprocess.run(login_cmd, check=False).returncode
    after = auth_status(exe, profile=prof)
    after["login_exit_code"] = rc
    after["switched"] = bool(rc == 0 and after.get("signed_in"))
    return after


def plan_council_models(usage_info: dict[str, Any], *, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Select 3 writer models, 3 council seat models, miner, and finisher from live pool quotas."""
    prof = profile or load_council_profile()
    m = prof["models"]
    signed_in = bool(usage_info.get("signed_in"))
    p_rem = float(usage_info.get("primary_remaining", usage_info.get("gemini_remaining", 0.0))) if signed_in else 0.0
    s_rem = float(usage_info.get("secondary_remaining", usage_info.get("claude_3p_remaining", 0.0))) if signed_in else 0.0
    has_key = bool(usage_info.get("has_api_key"))
    adc = bool(usage_info.get("adc_auth"))

    p_ok = p_rem >= MIN_POOL_QUOTA
    s_ok = s_rem >= MIN_POOL_QUOTA

    def _t(key: str) -> tuple[str, str]:
        pair = m[key]
        return (str(pair[0]), str(pair[1]))

    if p_ok and s_ok:
        if p_rem < 0.25 and s_rem >= 0.50:
            writers = [_t("secondary_strong_med"), _t("primary_strong_med"), _t("secondary_fast_high")]
            miner = _t("secondary_fast_med")
            finisher = _t("secondary_strong_high")
        else:
            writers = [_t("primary_strong_med"), _t("secondary_strong_med"), _t("primary_fast_high")]
            miner = _t("primary_fast_med")
            finisher = _t("primary_strong_high")
        council = {
            "scroller": _t("primary_fast_med"),
            "physics": _t("primary_strong_high"),
            "human_ear": _t("secondary_strong_med"),
        }
        return {
            "exhausted": False,
            "mode": "hybrid_multi_family",
            "use_api_key": False,
            "miner": miner,
            "writers": writers,
            "council": council,
            "finisher": finisher,
        }

    if s_ok and not p_ok:
        return {
            "exhausted": False,
            "mode": "secondary_pool_failover",
            "use_api_key": False,
            "miner": _t("secondary_fast_med"),
            "writers": [_t("secondary_strong_high"), _t("secondary_fast_high"), _t("secondary_strong_med")],
            "council": {
                "scroller": _t("secondary_fast_high"),
                "physics": _t("secondary_strong_high"),
                "human_ear": _t("secondary_strong_med"),
            },
            "finisher": _t("secondary_strong_high"),
        }

    if p_ok and not s_ok:
        return {
            "exhausted": False,
            "mode": "primary_pool_failover",
            "use_api_key": False,
            "miner": _t("primary_fast_med"),
            "writers": [_t("primary_strong_max"), _t("primary_fast_max"), _t("primary_alt_high")],
            "council": {
                "scroller": _t("primary_fast_high"),
                "physics": _t("primary_strong_max"),
                "human_ear": _t("primary_alt_high"),
            },
            "finisher": _t("primary_strong_max"),
        }

    if has_key or adc:
        return {
            "exhausted": False,
            "mode": "api_key_or_adc_failover",
            "use_api_key": has_key,
            "miner": _t("primary_fast_med"),
            "writers": [_t("primary_strong_max"), _t("primary_fast_max"), _t("primary_alt_high")],
            "council": {
                "scroller": _t("primary_fast_high"),
                "physics": _t("primary_strong_max"),
                "human_ear": _t("primary_alt_high"),
            },
            "finisher": _t("primary_strong_max"),
        }

    return {
        "exhausted": True,
        "mode": "exhausted",
        "use_api_key": False,
        "miner": None,
        "writers": [],
        "council": {},
        "finisher": None,
    }


def _extract_json_obj(raw: str) -> dict[str, Any]:
    from .writer import _extract_json_object

    return _extract_json_object(raw)


class CouncilOrchestrator:
    """Runs the 3-Model Writers' Room + 3-Seat Pairwise Council with quota failover & process-tree hygiene."""

    def __init__(
        self,
        *,
        cli_bin: str | None = None,
        usage_info: dict[str, Any] | None = None,
        call_fn: Callable[..., dict[str, Any]] | None = None,
        profile: dict[str, Any] | None = None,
    ):
        self.profile = profile or load_council_profile()
        self.cli_bin = cli_bin or find_cli_bin(self.profile)
        self.usage_info = usage_info if usage_info is not None else auth_status(self.cli_bin, profile=self.profile)
        self.plan = plan_council_models(self.usage_info, profile=self.profile)
        self._injected_call_fn = call_fn

    def _run_cli_once(
        self,
        prompt: str,
        *,
        system: str,
        model: str,
        effort: str,
        timeout_sec: float,
        use_api_key: bool = False,
    ) -> dict[str, Any]:
        from .writer import WriterError

        full_prompt = f"{system.strip()}\n\n{prompt.strip()}" if system.strip() else prompt.strip()
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        if use_api_key or self.plan.get("use_api_key"):
            key = resolve_fallback_api_key(self.profile)
            if key:
                env["GEMINI_API_KEY"] = key

        tmp_dir: tempfile.TemporaryDirectory[str] | None = None
        cmd = [
            self.cli_bin,
            *(self.profile.get("exec_flags") or ["--output-format", "json"]),
            "--model",
            model,
        ]
        t_flag = str(self.profile.get("timeout_flag") or "").strip()
        if t_flag:
            cmd.extend([t_flag, f"{max(20, int(timeout_sec))}s"])
        if effort and not model.endswith(("-none", "-low", "-medium", "-high", "-xhigh", "-max")):
            cmd.extend(["--effort", effort])
        p_flag = str(self.profile.get("prompt_prefix_flag") or "-p=")
        add_dir_flag = str(self.profile.get("add_dir_flag") or "--add-dir")
        if len(full_prompt) <= 19000:
            cmd.append(f"{p_flag}{full_prompt}")
        else:
            tmp_dir = tempfile.TemporaryDirectory(prefix="council_prompt_")
            pfile = Path(tmp_dir.name) / "task_prompt.txt"
            pfile.write_text(full_prompt, encoding="utf-8")
            cmd.extend([add_dir_flag, tmp_dir.name, f"{p_flag}Read {pfile.as_posix()} and return ONLY the requested JSON."])

        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            creationflags=creationflags,
            start_new_session=(os.name != "nt"),
        )
        try:
            out_b, err_b = proc.communicate(timeout=timeout_sec + 15.0)
        except subprocess.TimeoutExpired as exc:
            _kill_process_tree(proc.pid)
            proc.wait(timeout=5)
            raise WriterError(f"COUNCIL_TIMEOUT:{model} exceeded {timeout_sec:.0f}s") from exc
        except BaseException:
            if proc.poll() is None:
                _kill_process_tree(proc.pid)
                proc.wait(timeout=5)
            raise
        finally:
            if proc.poll() is None:
                _kill_process_tree(proc.pid)
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
            if tmp_dir is not None:
                tmp_dir.cleanup()

        out = out_b.decode("utf-8", "replace").strip()
        err = err_b.decode("utf-8", "replace").strip()
        envelope: dict[str, Any] = {}
        try:
            envelope = json.loads(out) if out.startswith("{") else {}
        except Exception:
            envelope = {}
        conv_id = str(envelope.get("conversation_id") or "").strip() or None
        cleanup_args = self.profile.get("cleanup_args") or []
        if conv_id and cleanup_args:
            subprocess.run(
                [self.cli_bin, *cleanup_args, conv_id],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )

        if proc.returncode != 0 or envelope.get("status") not in (None, "SUCCESS"):
            combined_err = f"{envelope.get('error') or ''} {err} {out[:300]}".strip()
            if QUOTA_ERR_RE.search(combined_err):
                raise WriterError(f"COUNCIL_QUOTA_ERROR:{model}:{combined_err[:260]}")
            if proc.returncode == 3 or "timeout" in combined_err.lower():
                raise WriterError(f"COUNCIL_TIMEOUT:{model}:{combined_err[:260]}")
            raise WriterError(f"COUNCIL_CLI_FAILED:{model}:exit={proc.returncode}:{combined_err[:280]}")

        resp_text = str(envelope.get("response") if "response" in envelope else out)
        return _extract_json_obj(resp_text)

    def call_with_failover(
        self,
        prompt: str,
        *,
        system: str = "",
        model: str,
        effort: str = "medium",
        timeout_sec: float = 210.0,
    ) -> dict[str, Any]:
        from .writer import WriterError

        headless = str(self.profile.get("headless_system") or "")
        eff_sys = f"{headless}\n{system}".strip()
        caller = self._injected_call_fn or self._run_cli_once
        m_cfg = self.profile["models"]
        p_hint = str(self.profile.get("primary_group_hint") or "pool-a").lower()
        try:
            return caller(prompt, system=eff_sys, model=model, effort=effort, timeout_sec=timeout_sec)
        except WriterError as exc:
            msg = str(exc)
            if "QUOTA_ERROR" not in msg and "TIMEOUT" not in msg:
                raise
            is_primary = p_hint in model.lower() or model.startswith("pool-a-")
            fallback_pair = m_cfg["secondary_strong_med"] if is_primary else m_cfg["primary_fast_high"]
            fb_model, fb_effort = str(fallback_pair[0]), str(fallback_pair[1])
            try:
                return caller(prompt, system=eff_sys, model=fb_model, effort=fb_effort, timeout_sec=timeout_sec)
            except WriterError:
                if resolve_fallback_api_key(self.profile) and self._injected_call_fn is None:
                    p_max = m_cfg["primary_fast_high"]
                    return self._run_cli_once(
                        prompt,
                        system=eff_sys,
                        model=str(p_max[0]),
                        effort=str(p_max[1]),
                        timeout_sec=timeout_sec,
                        use_api_key=True,
                    )
                raise

    def mine_facts(self, prompt: str) -> dict[str, Any]:
        m, eff = self.plan["miner"]
        return self.call_with_failover(
            prompt,
            system="Return strictly valid JSON only.",
            model=m,
            effort=eff,
            timeout_sec=150.0,
        )

    def write_drafts(self, prompts_and_slots: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        writers_cfg = self.plan["writers"]

        def _one(idx_pair: tuple[int, tuple[str, dict[str, Any]]]) -> dict[str, Any]:
            idx, (w_prompt, s_cfg) = idx_pair
            m, eff = writers_cfg[idx % len(writers_cfg)]
            d = self.call_with_failover(
                w_prompt,
                system="Return strictly valid JSON only. Zero prose outside JSON.",
                model=m,
                effort=eff,
                timeout_sec=210.0,
            )
            d["blueprint_id"] = s_cfg["blueprint_id"]
            d["lens"] = s_cfg["lens"]
            d["opening_kind"] = s_cfg["opening_kind"]
            d["writer_model"] = m
            if not d.get("levers"):
                d["levers"] = s_cfg["levers"]
            return d

        if self._injected_call_fn is not None:
            return [_one(pair) for pair in enumerate(prompts_and_slots)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(_one, enumerate(prompts_and_slots)))

    def judge_council(self, drafts: list[dict[str, Any]], facts_summary: str,
                      ending_arm: str | None = None) -> dict[str, Any]:
        from .ending import loop_note
        from .writer import _strip_q_markup

        n = len(drafts)
        hook_only_blocks = []
        full_blocks = []
        for idx, d in enumerate(drafts):
            rbeats = [b for b in (d.get("beats") or []) if isinstance(b, dict)]
            b12 = "\n".join(f"  ({i + 1}) [{b.get('role')}] {_strip_q_markup(b.get('text'))}" for i, b in enumerate(rbeats[:2]))
            all_b = "\n".join(f"  ({i + 1}) [{b.get('role')}] {_strip_q_markup(b.get('text'))}" for i, b in enumerate(rbeats))
            hdr = f"=== DRAFT {idx} ===\nTitle: {_strip_q_markup(d.get('title'))}\nHook Banner: {_strip_q_markup(d.get('hook_text'))}"
            hook_only_blocks.append(f"{hdr}\nOpening 0-12s:\n{b12}")
            full_blocks.append(f"{hdr}\nFull Spoken Script:\n{all_b}")

        seat_prompts = {
            "scroller": (
                "STAGE:COUNCIL_JUDGE\nSEAT:scroller\n"
                "You are Seat 1 of a 3-Judge Council: THE RUTHLESS BORED SCROLLER.\n"
                "You ONLY see the first 0-12 seconds (Title, Hook Banner, Beats 1-2) of 3 competing ~70-second science Shorts.\n"
                "Rank all 3 drafts from best [0..2] to worst on instant gut-punch magnitude, concrete curiosity gap, and zero throat-clearing.\n"
                "Add a draft index to `veto_indices` ONLY if Beat 1 is abstract boredom with zero stake that makes you swipe immediately.\n\n"
                + "\n\n".join(hook_only_blocks)
                + '\n\nReturn ONLY valid JSON: {"ranking": [0, 1, 2], "veto_indices": [], "fix_note": "1 concise sentence for the winning draft"}'
            ),
            "physics": (
                "STAGE:COUNCIL_JUDGE\nSEAT:physics\n"
                "You are Seat 2 of a 3-Judge Council: THE ASTROPHYSICS & ESCALATION SHOWRUNNER.\n"
                "Judge the 3 drafts on: (a) teaching a genuine causal A->B->C physical mechanism (not name-dropping jargon), "
                "(b) 100% physical accuracy & single-subject coherence against the primary facts, and (c) Wave-2 `climax` genuinely topping Wave-1 `twist`.\n"
                "Add a draft index to `veto_indices` ONLY if it states false physics, conflates two different objects, or has a flat anticlimax.\n\n"
                f"VERIFIED FACTS:\n{facts_summary}\n\n"
                + "\n\n".join(full_blocks)
                + '\n\nReturn ONLY valid JSON: {"ranking": [0, 1, 2], "veto_indices": [], "fix_note": "1 concise sentence to sharpen the winner"}'
            ),
            "human_ear": (
                "STAGE:COUNCIL_JUDGE\nSEAT:human_ear\n"
                "You are Seat 3 of a 3-Judge Council: THE HUMAN EAR & RAS STORY EDITOR.\n"
                "Note: By strict channel law, numbers and dates MUST use verbatim primary-source wording (never penalize verbatim numeric/date phrases).\n"
                "Rank all 3 drafts from best to worst on: (a) 100% complete grammatical thoughts (veto mid-sentence uppercase splices, dangling year fragments, or unintroduced acronyms), "
                "(b) plain, muscular spoken authority with real physical magnitudes + direct 'you/your' human stakes + clean conversational RAS re-hooks ('But this is not...', 'Wait, ...'), "
                "and (c) zero cheesy detective cosplay ('suspect/alibi/culprit/red-handed') and zero AI clichés.\n"
                "Add a draft index to `veto_indices` if the draft has broken grammar, cheesy detective cosplay, or zero spoken physical magnitude.\n"
                + (loop_note(ending_arm) + "\n\n")
                + "\n\n".join(full_blocks)
                + '\n\nReturn ONLY valid JSON: {"ranking": [0, 1, 2], "veto_indices": [], "fix_note": "1 concise sentence to smooth the winner\'s spoken flow"}'
            ),
        }

        council_cfg = self.plan["council"]

        def _judge_one(seat_name: str) -> dict[str, Any]:
            m, eff = council_cfg[seat_name]
            res = self.call_with_failover(
                seat_prompts[seat_name],
                system="Return strictly valid JSON only.",
                model=m,
                effort=eff,
                timeout_sec=160.0,
            )
            raw_rank = res.get("ranking") if isinstance(res, dict) else None
            clean_rank: list[int] = []
            if isinstance(raw_rank, list):
                for x in raw_rank:
                    try:
                        xi = int(x)
                        if 0 <= xi < n and xi not in clean_rank:
                            clean_rank.append(xi)
                    except (TypeError, ValueError):
                        pass
            for fallback_i in range(n):
                if fallback_i not in clean_rank:
                    clean_rank.append(fallback_i)
            vetoes = []
            for v in (res.get("veto_indices") or [] if isinstance(res, dict) else []):
                try:
                    vi = int(v)
                    if 0 <= vi < n and vi not in vetoes:
                        vetoes.append(vi)
                except (TypeError, ValueError):
                    pass
            return {
                "seat": seat_name,
                "model": m,
                "ranking": clean_rank,
                "veto_indices": vetoes,
                "fix_note": str((res or {}).get("fix_note") or "").strip()[:280],
            }

        seat_order = ["scroller", "physics", "human_ear"]
        if self._injected_call_fn is not None:
            seats = [_judge_one(s) for s in seat_order]
        else:
            with ThreadPoolExecutor(max_workers=3) as pool:
                seats = list(pool.map(_judge_one, seat_order))

        borda = {i: 0 for i in range(n)}
        veto_counts = {i: 0 for i in range(n)}
        physics_rank = {i: i for i in range(n)}
        for s in seats:
            for pos, d_idx in enumerate(s["ranking"]):
                borda[d_idx] += (n - pos)
                if s["seat"] == "physics":
                    physics_rank[d_idx] = pos
            for v_idx in s["veto_indices"]:
                veto_counts[v_idx] += 1

        ordered = sorted(range(n), key=lambda i: (veto_counts[i], -borda[i], physics_rank[i]))
        winner_idx = ordered[0]
        scores_out = []
        for i in range(n):
            eq_score = max(20, min(99, round(52 + (borda[i] - 3) * (46.0 / max(1, 2 * n))) - 16 * veto_counts[i]))
            scores_out.append(
                {
                    "index": i,
                    "borda_points": borda[i],
                    "vetoes": veto_counts[i],
                    "total": eq_score,
                }
            )
        winner_score = next(s["total"] for s in scores_out if s["index"] == winner_idx)
        fix_notes = [f"[{s['seat']}] {s['fix_note']}" for s in seats if s["fix_note"]]
        return {
            "winner_index": winner_idx,
            "winner_score": winner_score,
            "winner_vetoes": veto_counts[winner_idx],
            "scores": scores_out,
            "seats": seats,
            "combined_fix_notes": "\n".join(fix_notes),
        }

    def polish_or_repair(self, prompt: str) -> dict[str, Any]:
        m, eff = self.plan["finisher"]
        return self.call_with_failover(
            prompt,
            system="Return strictly valid JSON only.",
            model=m,
            effort=eff,
            timeout_sec=210.0,
        )
