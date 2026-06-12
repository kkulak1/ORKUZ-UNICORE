from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np


def generate_plots(results, job_kind):
    output_dir = Path(__file__).resolve().parent / "plots" / job_kind
    output_dir.mkdir(parents=True, exist_ok=True)

    # ====================================================
    # WSPÓLNA OS: liczba jobów
    # ====================================================
    jobs = [str(entry["jobs"]) for entry in results["pyunicore"]]
    x = np.arange(len(jobs))
    width = 0.35

    # ====================================================
    # WYKRES 1: Batch time vs liczba jobów
    # ====================================================
    plt.figure(figsize=(9, 5))

    py_batch = [e["batch_time"] for e in results["pyunicore"]]
    curl_batch = [e["batch_time"] for e in results["curl"]]

    plt.bar(x - width/2, py_batch, width, label="pyunicore")
    plt.bar(x + width/2, curl_batch, width, label="curl")

    plt.title("Czas wykonania batch vs liczba jobów")
    plt.xlabel("Liczba jobów")
    plt.ylabel("Czas [s]")
    plt.xticks(x, jobs)
    plt.grid(axis="y", alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "01_batch_time.png", dpi=300)
    plt.close()

    # ====================================================
    # WYKRES 2: Throughput scaling
    # ====================================================
    plt.figure(figsize=(9, 5))

    py_throughput = [e["throughput"] for e in results["pyunicore"]]
    curl_throughput = [e["throughput"] for e in results["curl"]]

    plt.plot(x, py_throughput, marker="o", label="pyunicore throughput")
    plt.plot(x, curl_throughput, marker="s", label="curl throughput")

    plt.title("Throughput vs liczba jobów")
    plt.xlabel("Liczba jobów")
    plt.ylabel("jobs / second")
    plt.xticks(x, jobs)
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "02_throughput.png", dpi=300)
    plt.close()

    # ====================================================
    # WYKRES 3: Scaling efficiency (speedup)
    # ====================================================
    plt.figure(figsize=(9, 5))

    def compute_speedup(series):
        base = series[0]
        return [e["batch_time"] / base for e in [series[0]]] + [
            series[0]["batch_time"] / e["batch_time"] for e in series
        ]

    # lepsza wersja stabilna:
    py_base = results["pyunicore"][0]["batch_time"]
    curl_base = results["curl"][0]["batch_time"]

    py_speedup = [py_base / e["batch_time"] for e in results["pyunicore"]]
    curl_speedup = [curl_base / e["batch_time"] for e in results["curl"]]

    plt.plot(x, py_speedup, marker="o", label="pyunicore speedup")
    plt.plot(x, curl_speedup, marker="s", label="curl speedup")
    plt.plot(x, [1,2,4,6,8,10][:len(x)], linestyle="--", label="ideal linear")

    plt.title("Scaling efficiency (Speedup)")
    plt.xlabel("Liczba jobów")
    plt.ylabel("Speedup")
    plt.xticks(x, jobs)
    plt.grid(alpha=0.3)
    plt.legend()

    plt.tight_layout()
    plt.savefig(output_dir / "03_speedup.png", dpi=300)
    plt.close()

    # ====================================================
    # WYKRES 4: Overhead breakdown (kluczowy wykres)
    # ====================================================
    plt.figure(figsize=(9, 5))

    py_submit = [e["submission_time"] for e in results["pyunicore"]]
    curl_submit = [e["submission_time"] for e in results["curl"]]

    py_cpu = [e["cpu_time"] for e in results["pyunicore"]]
    curl_cpu = [e["cpu_time"] for e in results["curl"]]

    py_lag = [e["batch_time"] - e["cpu_time"] for e in results["pyunicore"]]
    curl_lag = [e["batch_time"] - e["cpu_time"] for e in results["curl"]]

    plt.bar(x - width, py_submit, width, label="submit")
    plt.bar(x, py_cpu, width, label="cpu")
    plt.bar(x + width, py_lag, width, label="lag")

    plt.title("Breakdown czasu (submit / cpu / lag)")
    plt.xlabel("Liczba jobów")
    plt.ylabel("Czas [s]")
    plt.xticks(x, jobs)
    plt.grid(axis="y", alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "04_overhead_breakdown.png", dpi=300)
    plt.close()