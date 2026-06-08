import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

import pyunicore.client as uc
import pyunicore.credentials as creds

try:
    from .plot_results import generate_plots
except ImportError:
    from plot_results import generate_plots


BASE_URL = "https://localhost:8080/DEMO-SITE/rest/core"
AUTH = "demouser:test123"

SUBMISSION_ROUNDS = 30
PARALLEL_ROUNDS = 6
SORT_SIZES = [250, 500, 1000]
SORT_REPETITIONS = 3
SEED_BASE = 2026
POLL_INTERVAL_SECONDS = 0.5
MAX_POLL_ATTEMPTS = 240
TERMINAL_STATES = {"SUCCESSFUL", "FAILED", "ABORTED"}


def load_job_script():
    return (CURRENT_DIR / "merge_sort_job.py").read_text()


def build_job_description(script_text, mode, size=0, seed=0, sleep_seconds=0.25):
    return {
        "Executable": "python3",
        "Arguments": [
            "merge_sort_job.py",
            "--mode",
            mode,
            "--size",
            str(size),
            "--seed",
            str(seed),
            "--sleep",
            str(sleep_seconds),
        ],
        "Imports": [
            {
                "From": "inline://dummy",
                "To": "merge_sort_job.py",
                "Data": script_text,
            }
        ],
    }


def parse_job_stdout(stdout):
    data = {}
    patterns = {
        "mode": r"MODE\s*=\s*(\w+)",
        "size": r"SIZE\s*=\s*(\d+)",
        "seed": r"SEED\s*=\s*(\d+)",
        "sleep": r"SLEEP\s*=\s*([0-9]+\.?[0-9]*)",
        "checksum": r"CHECKSUM\s*=\s*(\d+)",
        "job_time": r"JOB_TIME\s*=\s*([0-9]+\.?[0-9]*)",
        "is_sorted": r"IS_SORTED\s*=\s*(True|False)",
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, stdout)
        if not match:
            continue
        if key in {"size", "seed", "checksum"}:
            data[key] = int(match.group(1))
        elif key in {"sleep", "job_time"}:
            data[key] = float(match.group(1))
        elif key == "is_sorted":
            data[key] = match.group(1) == "True"
        else:
            data[key] = match.group(1)

    return data


def create_pyunicore_client():
    credential = creds.UsernamePassword("demouser", "test123")
    transport = uc.Transport(credential, verify=False)
    return uc.Client(transport, BASE_URL)


def submit_pyunicore_job(client, script_text, mode, size=0, seed=0, sleep_seconds=0.25):
    submit_start = time.perf_counter()
    job = client.new_job(build_job_description(script_text, mode, size, seed, sleep_seconds))
    submission_time = time.perf_counter() - submit_start
    return {
        "job": job,
        "size": size,
        "seed": seed,
        "mode": mode,
        "submission_time": submission_time,
        "submit_started_at": submit_start,
    }


def finish_pyunicore_job(job_info):
    wait_start = time.perf_counter()
    job = job_info["job"]
    job.poll()
    stdout = job.working_dir.stat("/stdout").raw().read().decode()
    finished_at = time.perf_counter()

    result = parse_job_stdout(stdout)
    result.update(
        {
            "size": job_info["size"],
            "seed": job_info["seed"],
            "mode": job_info["mode"],
            "submission_time": job_info["submission_time"],
            "wait_time": finished_at - wait_start,
            "total_time": finished_at - job_info["submit_started_at"],
            "stdout": stdout,
        }
    )
    return result


def curl_post_job(payload):
    response = subprocess.run(
        [
            "curl",
            "-sS",
            "-k",
            "-u",
            AUTH,
            "-X",
            "POST",
            "-H",
            "Content-Type: application/json",
            "-H",
            "Accept: application/json",
            "-D",
            "-",
            "--data-binary",
            "@-",
            f"{BASE_URL}/jobs",
        ],
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )
    return response.stdout


def extract_location(header_output):
    for line in header_output.splitlines():
        if line.lower().startswith("location:"):
            return line.split(":", 1)[1].strip()
    raise RuntimeError("No Location header in curl response.")


def fetch_json(url):
    response = subprocess.run(
        ["curl", "-sS", "-k", "-u", AUTH, "-H", "Accept: application/json", url],
        capture_output=True,
        text=True,
        check=False,
    )
    return response.stdout


def fetch_stdout(storage_url):
    response = subprocess.run(
        [
            "curl",
            "-sS",
            "-k",
            "-u",
            AUTH,
            "-H",
            "Accept: application/octet-stream",
            f"{storage_url}/files/stdout",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return response.stdout


def submit_curl_job(script_text, mode, size=0, seed=0, sleep_seconds=0.25):
    payload = json.dumps(build_job_description(script_text, mode, size, seed, sleep_seconds))
    submit_start = time.perf_counter()
    header_output = curl_post_job(payload)
    submission_time = time.perf_counter() - submit_start
    return {
        "job_url": extract_location(header_output),
        "size": size,
        "seed": seed,
        "mode": mode,
        "submission_time": submission_time,
        "submit_started_at": submit_start,
    }


def wait_for_curl_job(job_url, poll_interval=POLL_INTERVAL_SECONDS, max_attempts=MAX_POLL_ATTEMPTS):
    state = None
    job_info = None
    for _ in range(max_attempts):
        job_output = fetch_json(job_url)
        try:
            job_info = json.loads(job_output)
        except json.JSONDecodeError:
            job_info = None
        state = job_info.get("status") if job_info else None
        if state in TERMINAL_STATES:
            return state, job_info
        time.sleep(poll_interval)
    return state, job_info


def finish_curl_job(job_info):
    wait_start = time.perf_counter()
    state, job_json = wait_for_curl_job(job_info["job_url"])
    storage_url = job_json["_links"]["workingDirectory"]["href"] if job_json else None
    stdout = fetch_stdout(storage_url) if storage_url else ""
    finished_at = time.perf_counter()

    result = parse_job_stdout(stdout)
    result.update(
        {
            "size": job_info["size"],
            "seed": job_info["seed"],
            "mode": job_info["mode"],
            "submission_time": job_info["submission_time"],
            "wait_time": finished_at - wait_start,
            "total_time": finished_at - job_info["submit_started_at"],
            "job_state": state,
            "stdout": stdout,
        }
    )
    return result


def summarize_runs(runs):
    return {
        "size": runs[0]["size"],
        "mode": runs[0]["mode"],
        "submission_median": median(run["submission_time"] for run in runs),
        "wait_median": median(run["wait_time"] for run in runs),
        "total_median": median(run["total_time"] for run in runs),
        "job_median": median(run["job_time"] for run in runs),
        "is_sorted": all(run.get("is_sorted", True) for run in runs),
        "runs": runs,
    }


def run_submission_benchmark(script_text):
    client = create_pyunicore_client()
    py_job_infos = []
    curl_job_infos = []

    py_submit_start = time.perf_counter()
    for index in range(SUBMISSION_ROUNDS):
        py_job_infos.append(submit_pyunicore_job(client, script_text, "noop", seed=SEED_BASE + index))
    py_wall = time.perf_counter() - py_submit_start

    curl_submit_start = time.perf_counter()
    for index in range(SUBMISSION_ROUNDS):
        curl_job_infos.append(submit_curl_job(script_text, "noop", seed=SEED_BASE + index))
    curl_wall = time.perf_counter() - curl_submit_start

    return {
        "name": "submission_overhead",
        "pyunicore": {
            "wall_time": py_wall,
            "jobs_per_second": SUBMISSION_ROUNDS / py_wall if py_wall > 0 else 0.0,
            "runs": [
                {
                    "mode": "noop",
                    "size": 0,
                    "submission_time": job_info["submission_time"],
                    "wait_time": 0.0,
                    "total_time": job_info["submission_time"],
                    "job_time": 0.0,
                }
                for job_info in py_job_infos
            ],
        },
        "curl": {
            "wall_time": curl_wall,
            "jobs_per_second": SUBMISSION_ROUNDS / curl_wall if curl_wall > 0 else 0.0,
            "runs": [
                {
                    "mode": "noop",
                    "size": 0,
                    "submission_time": job_info["submission_time"],
                    "wait_time": 0.0,
                    "total_time": job_info["submission_time"],
                    "job_time": 0.0,
                }
                for job_info in curl_job_infos
            ],
        },
    }


def run_parallel_sleep_benchmark(script_text):
    client = create_pyunicore_client()

    py_job_infos = []
    curl_job_infos = []

    py_submit_start = time.perf_counter()
    for index in range(PARALLEL_ROUNDS):
        py_job_infos.append(
            submit_pyunicore_job(client, script_text, "sleep", seed=SEED_BASE + index, sleep_seconds=0.4)
        )
    py_submission_wall = time.perf_counter() - py_submit_start
    py_wait_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=PARALLEL_ROUNDS) as pool:
        py_runs = list(pool.map(finish_pyunicore_job, py_job_infos))
    py_wall = py_submission_wall + (time.perf_counter() - py_wait_start)

    curl_submit_start = time.perf_counter()
    for index in range(PARALLEL_ROUNDS):
        curl_job_infos.append(
            submit_curl_job(script_text, "sleep", seed=SEED_BASE + index, sleep_seconds=0.4)
        )
    curl_submission_wall = time.perf_counter() - curl_submit_start
    curl_wait_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=PARALLEL_ROUNDS) as pool:
        curl_runs = list(pool.map(finish_curl_job, curl_job_infos))
    curl_wall = curl_submission_wall + (time.perf_counter() - curl_wait_start)

    return {
        "name": "parallel_sleep",
        "pyunicore": {
            "wall_time": py_wall,
            "submission_wall": py_submission_wall,
            "runs": py_runs,
        },
        "curl": {
            "wall_time": curl_wall,
            "submission_wall": curl_submission_wall,
            "runs": curl_runs,
        },
    }


def run_sort_benchmark(script_text):
    client = create_pyunicore_client()
    results = {"pyunicore": [], "curl": []}

    for index, size in enumerate(SORT_SIZES):
        print(f"\n--- Merge sort size: {size} ---")

        py_job_infos = []
        curl_job_infos = []

        py_submit_start = time.perf_counter()
        for repetition in range(SORT_REPETITIONS):
            seed = SEED_BASE + index * 100 + repetition
            py_job_infos.append(submit_pyunicore_job(client, script_text, "sort", size=size, seed=seed))
        py_submission_wall = time.perf_counter() - py_submit_start

        curl_submit_start = time.perf_counter()
        for repetition in range(SORT_REPETITIONS):
            seed = SEED_BASE + index * 100 + repetition
            curl_job_infos.append(submit_curl_job(script_text, "sort", size=size, seed=seed))
        curl_submission_wall = time.perf_counter() - curl_submit_start

        with ThreadPoolExecutor(max_workers=SORT_REPETITIONS) as pool:
            py_runs = list(pool.map(finish_pyunicore_job, py_job_infos))
        with ThreadPoolExecutor(max_workers=SORT_REPETITIONS) as pool:
            curl_runs = list(pool.map(finish_curl_job, curl_job_infos))

        for run in py_runs:
            run["submission_wall"] = py_submission_wall
        for run in curl_runs:
            run["submission_wall"] = curl_submission_wall

        results["pyunicore"].append(summarize_runs(py_runs))
        results["curl"].append(summarize_runs(curl_runs))

    return {
        "name": "merge_sort",
        "pyunicore": results["pyunicore"],
        "curl": results["curl"],
    }


def run_experiments():
    script_text = load_job_script()
    return {
        "submission_overhead": run_submission_benchmark(script_text),
        "parallel_sleep": run_parallel_sleep_benchmark(script_text),
        "merge_sort": run_sort_benchmark(script_text),
    }


def print_submission_summary(section):
    print("\n" + "=" * 78)
    print("1) SUBMISSION OVERHEAD - tiny noop jobs")
    print("=" * 78)
    print(f"{'Method':<12} {'Jobs':<8} {'Wall (s)':<12} {'Jobs/s':<12} {'Median submit (s)':<18}")
    print("-" * 78)
    for method in ("pyunicore", "curl"):
        runs = section[method]["runs"]
        median_submit = median(run["submission_time"] for run in runs)
        print(
            f"{method:<12} {len(runs):<8} {section[method]['wall_time']:<12.2f} {section[method]['jobs_per_second']:<12.2f} {median_submit:<18.4f}"
        )


def print_parallel_summary(section):
    print("\n" + "=" * 78)
    print("2) PARALLEL COMPLETION - short sleep jobs")
    print("=" * 78)
    print(f"{'Method':<12} {'Jobs':<8} {'Batch wall (s)':<15} {'Submit wall (s)':<15} {'Mean job (s)':<15}")
    print("-" * 78)
    for method in ("pyunicore", "curl"):
        runs = section[method]["runs"]
        mean_job = sum(run["job_time"] for run in runs) / len(runs)
        print(
            f"{method:<12} {len(runs):<8} {section[method]['wall_time']:<15.2f} {section[method]['submission_wall']:<15.2f} {mean_job:<15.4f}"
        )


def print_sort_summary(section):
    print("\n" + "=" * 78)
    print("3) MERGE SORT - real workload")
    print("=" * 78)
    print(f"{'Method':<12} {'Size':<10} {'Batch (s)':<12} {'Job med (s)':<12} {'Submit med (s)':<15} {'Sorted':<8}")
    print("-" * 78)
    for method in ("pyunicore", "curl"):
        for entry in sorted(section[method], key=lambda item: item["size"]):
            print(
                f"{method:<12} {entry['size']:<10} {entry['total_median']:<12.2f} {entry['job_median']:<12.4f} {entry['submission_median']:<15.4f} {str(entry['is_sorted']):<8}"
            )


def print_summary(results):
    print_submission_summary(results["submission_overhead"])
    print_parallel_summary(results["parallel_sleep"])
    print_sort_summary(results["merge_sort"])


def main():
    results = run_experiments()
    print_summary(results)
    generate_plots(results)
    print(f"\nWykresy zapisano w: {CURRENT_DIR / 'plots'}")


if __name__ == "__main__":
    main()