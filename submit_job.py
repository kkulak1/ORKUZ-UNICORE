import pyunicore.client as uc
import pyunicore.credentials as creds
import time

credential = creds.UsernamePassword("demouser", "test123")
transport = uc.Transport(credential, verify=False)
client = uc.Client(transport, "https://localhost:8080/DEMO-SITE/rest/core")

job_description = {
    "Executable": "python3",
    "Arguments": ["monte_carlo.py"],
    "Imports": [
        {"From": "inline://dummy", "To": "monte_carlo.py",
         "Data": open("monte_carlo.py").read()}
    ]
}

print("Wysyłam job do UNICORE...")
start = time.time()
job = client.new_job(job_description)
print(f"Job ID: {job.resource_url}")

job.poll()
elapsed = time.time() - start

stdout = job.working_dir.stat("/stdout").raw().read().decode()
print("\n--- Wynik ---")
print(stdout)
print(f"Całkowity czas: {elapsed:.2f}s")
