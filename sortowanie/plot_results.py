from pathlib import Path


def _output_dir(output_dir=None):
    base_dir = Path(__file__).resolve().parent
    directory = Path(output_dir) if output_dir else base_dir / "plots"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _submission_section(results, method):
    section = results["submission_overhead"][method]
    runs = section["runs"]
    return [run["submission_time"] for run in runs], section["wall_time"], section["jobs_per_second"]


def _parallel_section(results, method):
    section = results["parallel_sleep"][method]
    runs = section["runs"]
    return [run["job_time"] for run in runs], section["submission_wall"], section["wall_time"]


def _sort_section(results, method):
    entries = sorted(results["merge_sort"][method], key=lambda item: item["size"])
    sizes = [entry["size"] for entry in entries]
    return {
        "sizes": sizes,
        "job_median": [entry["job_median"] for entry in entries],
        "submission_median": [entry["submission_median"] for entry in entries],
        "batch_time": [entry["total_median"] for entry in entries],
    }


def generate_plots(results, output_dir=None):
    try:
        import matplotlib.pyplot as plt
    except Exception as exc:
        raise RuntimeError("Matplotlib is required to generate plots.") from exc

    output_path = _output_dir(output_dir)

    # 1. Submission overhead
    py_submit_times, py_submit_wall, py_jobs_per_second = _submission_section(results, "pyunicore")
    curl_submit_times, curl_submit_wall, curl_jobs_per_second = _submission_section(results, "curl")

    plt.figure(figsize=(9, 5))
    plt.boxplot([py_submit_times, curl_submit_times], tick_labels=["pyunicore", "curl"], showmeans=True)
    plt.title("Submission latency for noop jobs")
    plt.ylabel("Seconds")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "submission_latency_boxplot.png", dpi=180)
    plt.close()

    plt.figure(figsize=(8, 5))
    plt.bar(["pyunicore", "curl"], [py_jobs_per_second, curl_jobs_per_second], color=["#1f77b4", "#d62728"])
    plt.title("Submission throughput for noop jobs")
    plt.ylabel("Jobs per second")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "submission_throughput.png", dpi=180)
    plt.close()

    # 2. Parallel sleep jobs
    py_job_times, py_sleep_submit_wall, py_sleep_wall = _parallel_section(results, "pyunicore")
    curl_job_times, curl_sleep_submit_wall, curl_sleep_wall = _parallel_section(results, "curl")

    plt.figure(figsize=(8, 5))
    plt.bar(["pyunicore", "curl"], [py_sleep_wall, curl_sleep_wall], color=["#2ca02c", "#ff7f0e"])
    plt.title("Parallel sleep jobs: batch wall time")
    plt.ylabel("Seconds")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "parallel_sleep_batch_wall.png", dpi=180)
    plt.close()

    plt.figure(figsize=(8, 5))
    plt.bar(["pyunicore", "curl"], [py_sleep_submit_wall, curl_sleep_submit_wall], color=["#2ca02c", "#ff7f0e"])
    plt.title("Parallel sleep jobs: submission wall time")
    plt.ylabel("Seconds")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "parallel_sleep_submission_wall.png", dpi=180)
    plt.close()

    plt.figure(figsize=(9, 5))
    plt.boxplot([py_job_times, curl_job_times], tick_labels=["pyunicore", "curl"], showmeans=True)
    plt.title("Parallel sleep jobs: individual job time")
    plt.ylabel("Seconds")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "parallel_sleep_job_time_boxplot.png", dpi=180)
    plt.close()

    # 3. Merge sort workload
    py_sort = _sort_section(results, "pyunicore")
    curl_sort = _sort_section(results, "curl")

    plt.figure(figsize=(9, 5))
    plt.plot(py_sort["sizes"], py_sort["job_median"], marker="o", linewidth=2, label="pyunicore job")
    plt.plot(curl_sort["sizes"], curl_sort["job_median"], marker="o", linewidth=2, label="curl job")
    plt.title("Merge sort: median job time")
    plt.xlabel("Input size")
    plt.ylabel("Seconds")
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path / "merge_sort_job_time.png", dpi=180)
    plt.close()

    plt.figure(figsize=(9, 5))
    plt.plot(py_sort["sizes"], py_sort["batch_time"], marker="o", linewidth=2, label="pyunicore batch")
    plt.plot(curl_sort["sizes"], curl_sort["batch_time"], marker="o", linewidth=2, label="curl batch")
    plt.title("Merge sort: batch wall time")
    plt.xlabel("Input size")
    plt.ylabel("Seconds")
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path / "merge_sort_batch_time.png", dpi=180)
    plt.close()

    plt.figure(figsize=(9, 5))
    plt.plot(py_sort["sizes"], py_sort["submission_median"], marker="o", linewidth=2, label="pyunicore submit")
    plt.plot(curl_sort["sizes"], curl_sort["submission_median"], marker="o", linewidth=2, label="curl submit")
    plt.title("Merge sort: median submission time")
    plt.xlabel("Input size")
    plt.ylabel("Seconds")
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path / "merge_sort_submission_median.png", dpi=180)
    plt.close()


__all__ = ["generate_plots"]