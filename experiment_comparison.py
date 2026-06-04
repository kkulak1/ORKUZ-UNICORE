import pyunicore.client as uc
import pyunicore.credentials as creds
import subprocess
import time
import json

script = open("monte_carlo.py").read()

# --- Implementacja B: pyunicore ---
def run_pyunicore():
    credential = creds.UsernamePassword("demouser", "test123")
    transport = uc.Transport(credential, verify=False)
    client = uc.Client(transport, "https://localhost:8080/DEMO-SITE/rest/core")
    start = time.time()
    job = client.new_job({
        "Executable": "python3",
        "Arguments": ["monte_carlo.py"],
        "Imports": [{"From": "inline://dummy", "To": "monte_carlo.py", "Data": script}]
    })
    job.poll()
    stdout = job.working_dir.stat("/stdout").raw().read().decode()
    elapsed = time.time() - start
    pi = float([l for l in stdout.split('\n') if 'PI' in l][0].split('=')[1].strip())
    return elapsed, pi

# --- Implementacja A: curl ---
def run_curl():
    job_json = json.dumps({
        "Executable": "python3",
        "Arguments": ["monte_carlo.py"],
        "Imports": [{"From": "inline://dummy", "To": "monte_carlo.py", "Data": script}]
    })
    with open("job.json", "w") as f:
        f.write(job_json)

    start = time.time()
    r = subprocess.run([
        "curl", "-s", "-k", "-u", "demouser:test123",
        "-X", "POST",
        "-H", "Content-Type: application/json",
        "-H", "Accept: application/json",
        "-D", "-",
        "-d", f"@job.json",
        "https://localhost:8080/DEMO-SITE/rest/core/jobs"
    ], capture_output=True, text=True)

    job_id = [l for l in r.stdout.split('\n') if 'Location' in l][0].split('/')[-1].strip()

    # czekaj na wynik
    time.sleep(25)
    r2 = subprocess.run([
        "curl", "-s", "-k", "-u", "demouser:test123",
        "-H", "Accept: application/octet-stream",
        f"https://localhost:8080/DEMO-SITE/rest/core/storages/{job_id}-uspace/files/stdout"
    ], capture_output=True, text=True)

    elapsed = time.time() - start
    stdout = r2.stdout
    pi = float([l for l in stdout.split('\n') if 'PI' in l][0].split('=')[1].strip())
    return elapsed, pi

print("=" * 50)
print("EKSPERYMENT 2: pyunicore vs curl")
print("=" * 50)

print("\nUruchamiam pyunicore...")
t_py, pi_py = run_pyunicore()
print(f"pyunicore: PI={pi_py:.7f}, czas={t_py:.2f}s")

print("\nUruchamiam curl...")
t_curl, pi_curl = run_curl()
print(f"curl:      PI={pi_curl:.7f}, czas={t_curl:.2f}s")

print("\n" + "=" * 50)
print("PODSUMOWANIE")
print("=" * 50)
print(f"{'Metoda':<15} {'Czas (s)':<15} {'PI':<12}")
print("-" * 42)
print(f"{'pyunicore':<15} {t_py:<15.2f} {pi_py:<12.7f}")
print(f"{'curl':<15} {t_curl:<15.2f} {pi_curl:<12.7f}")
print(f"\nRóżnica czasu: {abs(t_py - t_curl):.2f}s")
