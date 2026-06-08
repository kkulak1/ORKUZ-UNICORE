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
from plot_results import generate_plots

BASE_URL = "https://localhost:8080/DEMO-SITE/rest/core"
AUTH = "demouser:test123"

# --- PARAMETRY ZMNIEJSZONE DO SZYBKICH TESTÓW DIAGNOSTYCZNYCH ---
EXPERIMENT_SIZES = [500000, 1000000, 2000000]  # Małe paczki, ułatwiające debugowanie
REPETITIONS = 1                 # Tylko 1 powtórzenie na próbę dla natychmiastowego wyniku
SEED_BASE = 2026
POLL_INTERVAL_SECONDS = 0.5


def load_job_script():
    script_path = Path(__file__).resolve().with_name("merge_sort_job.py")
    return script_path.read_text()


def build_job_description(script_text, size, seed):
    return {
        "Executable": "python3",
        "Arguments": [
            "merge_sort_job.py",
            "--mode", "sort",      # Informujemy skrypt, że ma sortować
            "--size", str(size),   # Przekazujemy rozmiar tablicy
            "--seed", str(seed)    # Przekazujemy seed dla generatora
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
        "sort_time": r"JOB_TIME\s*=\s*([0-9]+\.?[0-9]*)",  # Dopasowane do Twojego skryptu
        "is_sorted": r"IS_SORTED\s*=\s*(True|False)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, stdout)
        if match:
            if key == "sort_time":
                data[key] = float(match.group(1))
            else:
                data[key] = match.group(1) == "True"
    return data

def submit_pyunicore_job(client, size, seed, script_text):
    t0 = time.perf_counter()
    job = client.new_job(build_job_description(script_text, size, seed))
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
    print(f"[pyunicore] Rozpoczęto monitorowanie zadania dla N={size}...", flush=True)
    
    attempts = 0
    while True:
        try:
            job.poll()
            status = job.properties.get("status")
            attempts += 1
            
            if attempts % 4 == 1:
                print(f"[pyunicore] Zadanie (N={size}) ma status: '{status}'", flush=True)

            if status in {"SUCCESSFUL", "FAILED", "ABORTED"}:
                print(f"[pyunicore] Zadanie (N={size}) zakończyło pracę jako: {status}", flush=True)
                break
        except Exception as e:
            print(f"[pyunicore][OSTRZEŻENIE] Problem z odpytaniem serwera: {e}", flush=True)
        time.sleep(POLL_INTERVAL_SECONDS)

    # --- DIAGNOSTYKA BŁĘDÓW ---
    stdout, stderr = "", ""
    try:
        stdout = job.working_dir.stat("/stdout").raw().read().decode()
    except Exception:
        pass
    try:
        stderr = job.working_dir.stat("/stderr").raw().read().decode()
    except Exception:
        pass

    if job.properties.get("status") == "FAILED" and stderr:
        print(f"\n[pyunicore][!!!] BŁĄD WYKONANIA NA KLASTRZE (N={size}):\n{stderr}\n", flush=True)

    total_time = time.perf_counter() - job_info["start_time"]
    res = parse_job_stdout(stdout)
    res["size"] = size
    res["submission_time"] = job_info["submission_time"]
    res["total_time"] = total_time
    res["sort_time"] = res.get("sort_time", 0.0)
    res["is_sorted"] = res.get("is_sorted", False)
    res["framework_lag"] = total_time - res["sort_time"] - job_info["submission_time"]
    return res


def submit_curl_job(size, seed, script_text):
    payload = json.dumps(build_job_description(script_text, size, seed))
    t0 = time.perf_counter()
    res = subprocess.run(
        [
            "curl", "-sS", "-k", "-u", AUTH, "-X", "POST",
            "-H", "Content-Type: application/json",
            "-H", "Accept: application/json", "-D", "-",
            "--data-binary", "@-", f"{BASE_URL}/jobs"
        ],
        input=payload, text=True, capture_output=True, check=True
    )
    t1 = time.perf_counter()

    job_url = None
    for line in res.stdout.splitlines():
        if line.lower().startswith("location:"):
            job_url = line.split(":", 1)[1].strip()
            break

    return {
        "job_url": job_url,
        "size": size,
        "submission_time": t1 - t0,
        "start_time": t0,
    }


def finish_curl_job(job_info):
    job_url = job_info["job_url"]
    size = job_info["size"]
    print(f"[curl] Rozpoczęto monitorowanie zadania dla N={size}...", flush=True)
    
    attempts = 0
    while True:
        res = subprocess.run(
            ["curl", "-sS", "-k", "-u", AUTH, "-H", "Accept: application/json", job_url],
            capture_output=True, text=True, check=False
        )
        try:
            job_json = json.loads(res.stdout)
            status = job_json.get("status")
            attempts += 1
            
            if attempts % 4 == 1:
                print(f"[curl] Zadanie (N={size}) ma status: '{status}'", flush=True)
                
            if status in {"SUCCESSFUL", "FAILED", "ABORTED"}:
                print(f"[curl] Zadanie (N={size}) zakończyło pracę jako: {status}", flush=True)
                break
        except Exception:
            pass
        time.sleep(POLL_INTERVAL_SECONDS)

    stdout_content, stderr_content = "", ""
    try:
        job_json = json.loads(res.stdout)
        storage_url = job_json["_links"]["workingDirectory"]["href"]
        
        # Pobieranie stdout
        stdout_res = subprocess.run(
            ["curl", "-sS", "-k", "-u", AUTH, "-H", "Accept: application/octet-stream", f"{storage_url}/files/stdout"],
            capture_output=True, text=True, check=False
        )
        stdout_content = stdout_res.stdout

        # Pobieranie stderr
        stderr_res = subprocess.run(
            ["curl", "-sS", "-k", "-u", AUTH, "-H", "Accept: application/octet-stream", f"{storage_url}/files/stderr"],
            capture_output=True, text=True, check=False
        )
        stderr_content = stderr_res.stdout
    except Exception:
        pass

    if status == "FAILED" and stderr_content:
        print(f"\n[curl][!!!] BŁĄD WYKONANIA NA KLASTRZE (N={size}):\n{stderr_content}\n", flush=True)

    total_time = time.perf_counter() - job_info["start_time"]
    res_data = parse_job_stdout(stdout_content)
    res_data["size"] = size
    res_data["submission_time"] = job_info["submission_time"]
    res_data["total_time"] = total_time
    res_data["sort_time"] = res_data.get("sort_time", 0.0)
    res_data["is_sorted"] = res_data.get("is_sorted", False)
    res_data["framework_lag"] = total_time - res_data["sort_time"] - job_info["submission_time"]
    return res_data


def aggregate_results(runs, batch_time):
    return {
        "size": runs[0]["size"],
        "batch_time": batch_time,
        "submission_time": median(r["submission_time"] for r in runs),
        "sort_time": median(r["sort_time"] for r in runs),
        "framework_lag": median(r["framework_lag"] for r in runs),
        "total_time": median(r["total_time"] for r in runs),
        "is_sorted": all(r.get("is_sorted", False) for r in runs)
    }


def run_experiments():
    script_text = load_job_script()
    results = {"pyunicore": [], "curl": []}

    for idx, size in enumerate(EXPERIMENT_SIZES):
        print(f"\n>>> Badanie rozmiaru próby: {size} <<<", flush=True)

        # --- PYUNICORE ---
        py_start = time.perf_counter()
        client = uc.Client(uc.Transport(creds.UsernamePassword("demouser", "test123"), verify=False), BASE_URL)
        py_infos = [submit_pyunicore_job(client, size, SEED_BASE + idx * 10 + r, script_text) for r in range(REPETITIONS)]
        print(f"[pyunicore] Wysłano zadania. Przejście do analizy końcowej...", flush=True)
        with ThreadPoolExecutor(max_workers=REPETITIONS) as pool:
            py_runs = list(pool.map(finish_pyunicore_job, py_infos))
        py_batch_time = time.perf_counter() - py_start
        results["pyunicore"].append(aggregate_results(py_runs, py_batch_time))

        # --- CURL ---
        curl_start = time.perf_counter()
        curl_infos = [submit_curl_job(size, SEED_BASE + idx * 10 + r, script_text) for r in range(REPETITIONS)]
        print(f"[curl] Wysłano zadania REST. Przejście do analizy końcowej...", flush=True)
        with ThreadPoolExecutor(max_workers=REPETITIONS) as pool:
            curl_runs = list(pool.map(finish_curl_job, curl_infos))
        curl_batch_time = time.perf_counter() - curl_start
        results["curl"].append(aggregate_results(curl_runs, curl_batch_time))

    return results


def main():
    results = run_experiments()
    print("\n" + "=" * 80, flush=True)
    print(f"{'Metoda':<12} {'Rozmiar':<10} {'Batch (s)':<12} {'T_submit (s)':<15} {'T_cpu (s)':<12} {'Narzut (s)'}", flush=True)
    print("-" * 80, flush=True)
    for m in ("pyunicore", "curl"):
        for e in sorted(results[m], key=lambda x: x["size"]):
            print(f"{m:<12} {e['size']:<10} {e['batch_time']:<12.2f} {e['submission_time']:<15.4f} {e['sort_time']:<12.4f} {e['framework_lag']:<12.2f}", flush=True)
    
    generate_plots(results)
    print(f"\n[SUKCES] Wykresy zostały wygenerowane w folderze /plots", flush=True)


if __name__ == "__main__":
    main()