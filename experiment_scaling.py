import pyunicore.client as uc
import pyunicore.credentials as creds
import time
import json

# połączenie z UNICORE
credential = creds.UsernamePassword("demouser", "test123")
transport = uc.Transport(credential, verify=False)
client = uc.Client(transport, "https://localhost:8080/DEMO-SITE/rest/core")

script = open("monte_carlo.py").read()

def job_description():
    return {
        "Executable": "python3",
        "Arguments": ["monte_carlo.py"],
        "Imports": [{
            "From": "inline://dummy",
            "To": "monte_carlo.py",
            "Data": script
        }]
    }

def run_experiment(n_jobs):
    print(f"\n--- Eksperyment: {n_jobs} job(ów) równolegle ---")
    start = time.time()

    # wyślij wszystkie joby naraz
    jobs = []
    for i in range(n_jobs):
        job = client.new_job(job_description())
        jobs.append(job)
        print(f"  Wysłano job {i+1}/{n_jobs}: {job.resource_url.split('/')[-1]}")

    # czekaj na wszystkie
    results = []
    for i, job in enumerate(jobs):
        job.poll()
        stdout = job.working_dir.stat("/stdout").raw().read().decode()
        # wyciągnij PI i czas z wyniku
        pi = float([l for l in stdout.split('\n') if 'PI' in l][0].split('=')[1].strip())
        t  = float([l for l in stdout.split('\n') if 'Time' in l][0].split('=')[1].strip().split()[0])
        results.append({"pi": pi, "time": t})
        print(f"  Job {i+1}: PI={pi}, czas={t}s")

    total = time.time() - start
    avg_pi = sum(r["pi"] for r in results) / len(results)
    print(f"  Średnie PI: {avg_pi:.7f}")
    print(f"  Całkowity czas: {total:.2f}s")
    return total, avg_pi

# przeprowadź eksperymenty
print("=" * 50)
print("EKSPERYMENT 1: Skalowanie liczby równoległych jobów")
print("=" * 50)

wyniki = {}
for n in [1, 2, 4]:
    total, avg_pi = run_experiment(n)
    wyniki[n] = total

print("\n" + "=" * 50)
print("PODSUMOWANIE WYNIKÓW")
print("=" * 50)
print(f"{'Joby':<10} {'Czas (s)':<15} {'Speedup':<10}")
print("-" * 35)
base = wyniki[1]
for n, t in wyniki.items():
    speedup = (base * 1) / t
    print(f"{n:<10} {t:<15.2f} {speedup:<10.2f}")
