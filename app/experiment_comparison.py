import json
import argparse
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median, stdev

import pyunicore.client as uc
import pyunicore.credentials as creds
from plot_results import generate_plots

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

# =========================
# CONFIG
# =========================

BASE_URL = "https://localhost:8080/DEMO-SITE/rest/core"
AUTH = "demouser:test123"

WORKLOAD_SIZE = 1_000_000

EXPERIMENT_JOBS = [1, 2, 4, 6, 8, 10]
SEED_BASE = 2026
POLL_INTERVAL_SECONDS = 0.5


# =========================
# JOB SETUP
# =========================

JOB_VARIANTS = {
    "merge_sort": {
        "script_file": "merge_sort_job.py",
        "job_name": "merge_sort_job.py",
        "mode": "sort",
        "imports_to": "merge_sort_job.py",
    },
    "monte_carlo": {
        "script_file": "monte_carlo_2D.py",
        "job_name": "monte_carlo_job.py",
        "mode": "mc2d",
        "imports_to": "monte_carlo_job.py",
    },
}


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "job_kind",
        nargs="?",
        choices=["merge_sort", "monte_carlo"],
        default="monte_carlo",
        help="Select which job to run.",
    )
    return parser.parse_args()


def load_job_script(job_kind):
    # Wczytujemy treść skryptu, który zostanie wysłany jako inline import.
    variant = JOB_VARIANTS[job_kind]
    script_path = Path(__file__).resolve().with_name(variant["script_file"])
    return script_path.read_text()


def build_job_description(script_text, size, seed, job_kind):
    variant = JOB_VARIANTS[job_kind]

    # UNICORE uruchamia Pythona z podanymi argumentami
    return {
        "Executable": "python3",
        "Arguments": [
            variant["job_name"],
            "--mode", variant["mode"],
            "--size", str(size),
            "--seed", str(seed),
        ],
        "Imports": [
            {
                "From": "inline://dummy",
                "To": variant["imports_to"],
                "Data": script_text,
            }
        ],
    }


# =========================
# PARSER
# =========================

def parse_job_stdout(stdout):
    data = {}

    # Wyciąganie odpowiednich metryk
    patterns = {
        "cpu_time": r"JOB_TIME\s*=\s*([0-9]+\.?[0-9]*)",
        "result": r"RESULT\s*=\s*([0-9]+\.?[0-9]*)",
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, stdout)
        if match:
            data[key] = float(match.group(1))

    return data


# =========================
# SAFE CURL STDOUT FETCH
# =========================

def fetch_stdout(storage_url):
    # Zabezpieczenie na to, że UNICORE może mieć różne struktury katalogów
    candidates = [
        f"{storage_url}/files/stdout",
        f"{storage_url}/stdout",
        f"{storage_url}/workingDirectory/stdout",
    ]

    for url in candidates:
        try:
            res = subprocess.run(
                ["curl", "-sS", "-k", "-u", AUTH, "-H", "Accept: application/octet-stream", url],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if res.stdout and "<html" not in res.stdout.lower():
                return res.stdout
        except Exception:
            continue

    return ""


# =========================
# PYUNICORE
# =========================

def submit_pyunicore_job(client, size, seed, script_text, job_kind):
    # Mierzymy sam czas wysłania joba do klienta UNICORE.
    t0 = time.perf_counter()
    job = client.new_job(build_job_description(script_text, size, seed, job_kind))
    t1 = time.perf_counter()

    return {
        "job": job,
        "size": size,
        "submission_time": t1 - t0,
        "start_time": t0,
    }


def finish_pyunicore_job(job_info):
    job = job_info["job"]
    size = job_info["size"]

    # Czekamy na zakończenie i dopiero potem pobieramy stdout/stderr.
    while True:
        job.poll()
        status = job.properties.get("status")

        if status in {"SUCCESSFUL", "FAILED", "ABORTED"}:
            break

        time.sleep(POLL_INTERVAL_SECONDS)

    stdout, stderr = "", ""

    # Pobieramy stdout i stderr z katalogu roboczego joba
    try:
        stdout = job.working_dir.stat("/stdout").raw().read().decode()
    except Exception:
        pass

    try:
        stderr = job.working_dir.stat("/stderr").raw().read().decode()
    except Exception:
        pass

    res = parse_job_stdout(stdout)

    return {
        "size": size,
        "submission_time": job_info["submission_time"],
        "cpu_time": res.get("cpu_time", 0.0),
        "framework_lag": 0.0,
    }


# =========================
# CURL
# =========================

def submit_curl_job(size, seed, script_text, job_kind):
    payload = json.dumps(build_job_description(script_text, size, seed, job_kind))

    # Wersja bez biblioteki pyunicore: wysyłamy JSON przez curl.
    t0 = time.perf_counter()

    res = subprocess.run(
        [
            "curl", "-sS", "-k", "-u", AUTH,
            "-X", "POST",
            "-H", "Content-Type: application/json",
            "-H", "Accept: application/json",
            "-D", "-",
            "--data-binary", "@-",
            f"{BASE_URL}/jobs",
        ],
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )

    t1 = time.perf_counter()

    job_url = None
    for line in res.stdout.splitlines():
        if line.lower().startswith("location:"):
            job_url = line.split(":", 1)[1].strip()

    return {
        "job_url": job_url,
        "size": size,
        "submission_time": t1 - t0,
    }


def finish_curl_job(job_info):
    job_url = job_info["job_url"]
    size = job_info["size"]

    # Polling aż job się skończy
    while True:
        res = subprocess.run(
            ["curl", "-sS", "-k", "-u", AUTH, "-H", "Accept: application/json", job_url],
            capture_output=True,
            text=True,
        )

        try:
            job_json = json.loads(res.stdout)
            status = job_json.get("status")

            if status in {"SUCCESSFUL", "FAILED", "ABORTED"}:
                storage_url = job_json["_links"]["workingDirectory"]["href"]
                stdout = fetch_stdout(storage_url)
                break
        except Exception:
            pass

        time.sleep(POLL_INTERVAL_SECONDS)

    res = parse_job_stdout(stdout)

    return {
        "size": size,
        "submission_time": job_info["submission_time"],
        "cpu_time": res.get("cpu_time", 0.0),
        "framework_lag": 0.0,
    }


# =========================
# GRID
# =========================

def build_grid_result(runs, batch_time, n_jobs):
    lags = [r.get("framework_lag", 0.0) for r in runs]

    # Metryki do
    return {
        "jobs": n_jobs,
        "batch_time": batch_time,
        "throughput": n_jobs / batch_time,
        "submission_time": median(r["submission_time"] for r in runs),
        "cpu_time": sum(r.get("cpu_time", 0.0) for r in runs),
        "framework_lag": median(lags) if lags else 0.0,
        "framework_lag_min": min(lags) if lags else 0.0,
        "framework_lag_max": max(lags) if lags else 0.0,
        "framework_lag_std": stdev(lags) if len(lags) > 1 else 0.0,
        "wall_time": batch_time,
    }


# =========================
# EXPERIMENTS
# =========================

def run_experiments(job_kind):
    script_text = load_job_script(job_kind)

    results = {"pyunicore": [], "curl": []}

    # Klient testowy do pyunicore: demouser
    client = uc.Client(
        uc.Transport(creds.UsernamePassword("demouser", "test123"), verify=False),
        BASE_URL,
    )

    for n_jobs in EXPERIMENT_JOBS:
        print(f"\n>>> JOBS = {n_jobs} <<<", flush=True)

        # Uruchamianie jobów przez unicore
        py_start = time.perf_counter()

        py_infos = [
            submit_pyunicore_job(client, WORKLOAD_SIZE, SEED_BASE + i, script_text, job_kind)
            for i in range(n_jobs)
        ]

        with ThreadPoolExecutor(max_workers=n_jobs) as pool:
            py_runs = list(pool.map(finish_pyunicore_job, py_infos))

        py_total = time.perf_counter() - py_start

        results["pyunicore"].append(build_grid_result(py_runs, py_total, n_jobs))

        # Powtórzenie tego samego dla CURL
        curl_start = time.perf_counter()

        curl_infos = [
            submit_curl_job(WORKLOAD_SIZE, SEED_BASE + i, script_text, job_kind)
            for i in range(n_jobs)
        ]

        with ThreadPoolExecutor(max_workers=n_jobs) as pool:
            curl_runs = list(pool.map(finish_curl_job, curl_infos))

        curl_total = time.perf_counter() - curl_start

        results["curl"].append(build_grid_result(curl_runs, curl_total, n_jobs))

    return results


# =========================
# MAIN
# =========================

def main():
    args = parse_args()
    results = run_experiments(args.job_kind)

    print("\n" + "=" * 80)
    print(f"{'Method':<12} {'Jobs':<6} {'Batch':<10} {'Submit':<10} {'CPU':<10} {'Throughput':<12}")
    print("-" * 80)

    for m in ("pyunicore", "curl"):
        for e in results[m]:
            print(
                f"{m:<12} {e['jobs']:<6} {e['batch_time']:<10.2f} "
                f"{e['submission_time']:<10.4f} {e['cpu_time']:<10.2f} "
                f"{e['throughput']:<12.4f}"
            )

    generate_plots(results, args.job_kind)
    print("\n[SUCCESS] plots generated")


if __name__ == "__main__":
    main()