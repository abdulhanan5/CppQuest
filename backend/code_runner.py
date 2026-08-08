"""Compile & run C++ in the cloud — no local toolchain or Docker required.

Provider is pluggable via the CPPQUEST_RUNNER env var so we're never hostage to a
single free service going away:

    wandbox  (default) — https://wandbox.org, no API key
    judge0             — RapidAPI Judge0, needs JUDGE0_KEY (+ optional JUDGE0_HOST)
    piston             — a Piston instance, set PISTON_URL (public API is whitelist-only
                         since 2026-02-15, so this must point at your own/whitelisted host)

All providers return the same shape:
    {ok, stdout, stderr, compile_output, error}
so the rest of the app doesn't care which one is active.
"""
import json
import logging
import os
import time
import urllib.error
import urllib.request

_log = logging.getLogger("cppquest.runner")

_HTTP_TIMEOUT = 30
PROVIDER = os.environ.get("CPPQUEST_RUNNER", "wandbox").lower()


def _post(url, payload, headers=None):
    data = json.dumps(payload).encode("utf-8")
    hdr = {"Content-Type": "application/json", "Accept": "application/json",
           "User-Agent": "cppquest/1.0"}
    if headers:
        hdr.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdr, method="POST")
    with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get(url, headers=None):
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "cppquest/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _blank():
    return {"ok": False, "stdout": "", "stderr": "", "compile_output": "", "error": None}


# ---- Wandbox ---------------------------------------------------------------

_WANDBOX = os.environ.get("WANDBOX_URL", "https://wandbox.org")
_WANDBOX_COMPILER = os.environ.get("WANDBOX_COMPILER", "gcc-13.2.0")


def _run_wandbox(source, stdin):
    res = _blank()
    payload = {
        "compiler": _WANDBOX_COMPILER,
        "code": source,
        "stdin": stdin or "",
        "options": "warning,gnu++17",
        "compiler-option-raw": "-std=gnu++17",
    }
    try:
        data = _post(f"{_WANDBOX}/api/compile.json", payload)
    except urllib.error.HTTPError as e:
        res["error"] = f"Wandbox HTTP {e.code}: {e.reason}"
        return res
    except (urllib.error.URLError, TimeoutError) as e:
        res["error"] = f"Could not reach Wandbox ({e}). Check your internet connection."
        return res
    res["ok"] = True
    res["stdout"] = data.get("program_output", "") or data.get("program_message", "") or ""
    res["stderr"] = data.get("program_error", "") or ""
    res["compile_output"] = data.get("compiler_error", "") or ""
    return res


# ---- Judge0 (RapidAPI) -----------------------------------------------------

_JUDGE0_HOST = os.environ.get("JUDGE0_HOST", "judge0-ce.p.rapidapi.com")
_JUDGE0_KEY = os.environ.get("JUDGE0_KEY", "")
_JUDGE0_CPP_ID = int(os.environ.get("JUDGE0_CPP_ID", "54"))  # C++ (GCC 9.2.0)


def _run_judge0(source, stdin):
    res = _blank()
    if not _JUDGE0_KEY:
        res["error"] = "Judge0 selected but JUDGE0_KEY is not set."
        return res
    headers = {"X-RapidAPI-Key": _JUDGE0_KEY, "X-RapidAPI-Host": _JUDGE0_HOST}
    base = f"https://{_JUDGE0_HOST}"
    try:
        sub = _post(f"{base}/submissions?base64_encoded=false&wait=true",
                    {"source_code": source, "language_id": _JUDGE0_CPP_ID, "stdin": stdin or ""},
                    headers=headers)
    except urllib.error.HTTPError as e:
        res["error"] = f"Judge0 HTTP {e.code}: {e.reason}"
        return res
    except (urllib.error.URLError, TimeoutError) as e:
        res["error"] = f"Could not reach Judge0 ({e})."
        return res
    res["ok"] = True
    res["stdout"] = sub.get("stdout") or ""
    res["stderr"] = sub.get("stderr") or ""
    res["compile_output"] = sub.get("compile_output") or ""
    return res


# ---- Piston (self-hosted / whitelisted) ------------------------------------

_PISTON_URL = os.environ.get("PISTON_URL", "https://emkc.org/api/v2/piston")
_piston_version = None


def _run_piston(source, stdin):
    res = _blank()
    global _piston_version
    try:
        if _piston_version is None:
            runtimes = _get(f"{_PISTON_URL}/runtimes")
            for rt in runtimes:
                if rt.get("language") in ("c++", "cpp"):
                    _piston_version = rt.get("version")
                    break
            _piston_version = _piston_version or "10.2.0"
        data = _post(f"{_PISTON_URL}/execute", {
            "language": "c++", "version": _piston_version,
            "files": [{"name": "main.cpp", "content": source}],
            "stdin": stdin or "", "compile_timeout": 10000, "run_timeout": 5000,
        })
    except urllib.error.HTTPError as e:
        res["error"] = f"Piston HTTP {e.code}: {e.reason}"
        return res
    except (urllib.error.URLError, TimeoutError) as e:
        res["error"] = f"Could not reach Piston ({e})."
        return res
    run_stage = data.get("run", {}) or {}
    compile_stage = data.get("compile", {}) or {}
    res["ok"] = True
    res["stdout"] = run_stage.get("stdout", "") or ""
    res["stderr"] = run_stage.get("stderr", "") or ""
    res["compile_output"] = compile_stage.get("stderr", "") or ""
    return res


_PROVIDERS = {"wandbox": _run_wandbox, "judge0": _run_judge0, "piston": _run_piston}


def run_cpp(source: str, stdin: str = "") -> dict:
    runner = _PROVIDERS.get(PROVIDER, _run_wandbox)
    try:
        return runner(source, stdin)
    except Exception:  # noqa: BLE001
        # Log the real cause for us; hand the client an opaque message. Raw
        # exception text can leak file paths, hostnames and config details.
        _log.exception("C++ runner (%s) failed", PROVIDER)
        return {**_blank(), "error": "The code runner is temporarily unavailable. Please try again."}


def check_challenge(source: str, expected_stdout: str, stdin: str = "") -> dict:
    """Run source and compare trimmed stdout against expected output.

    Correctness is judged purely on stdout matching, since compiler *warnings*
    also appear in compile_output.
    """
    res = run_cpp(source, stdin)
    if not res["ok"]:
        return {**res, "passed": False}
    got = (res["stdout"] or "").strip()
    expected = expected_stdout.strip()
    return {**res, "passed": got == expected, "expected": expected, "got": got}
