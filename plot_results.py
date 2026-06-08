#!/usr/bin/env python3
import re
import subprocess
import argparse
import sys
import json
import os

def parse_scaling(stdout: str):
    experiments = {}
    # split into blocks by Eksperyment header
    blocks = re.split(r"\n--- Eksperyment: ", stdout)
    for b in blocks:
        m = re.match(r"(\d+)", b)
        if not m:
            continue
        n = int(m.group(1))
        # find "Całkowity czas: Xs"
        tm = re.search(r"Całkowity czas:\s*([0-9]+\.?[0-9]*)s", b)
        if tm:
            experiments[n] = float(tm.group(1))
    return experiments

def parse_comparison(stdout: str):
    res = {}
    # look for lines like: "pyunicore: PI=..., czas=...s"
    m_py = re.search(r"pyunicore:.*PI=([0-9eE.+-]+),.*czas=([0-9]+\.?[0-9]*)s", stdout)
    if m_py:
        res['pyunicore'] = {'time': float(m_py.group(2)), 'pi': float(m_py.group(1))}
    m_curl = re.search(r"curl:.*PI=([0-9eE.+-]+),.*czas=([0-9]+\.?[0-9]*)s", stdout)
    if m_curl:
        res['curl'] = {'time': float(m_curl.group(2)), 'pi': float(m_curl.group(1))}
    # fallback: table summary
    if not res:
        # try to find lines from PODSUMOWANIE table
        lines = stdout.splitlines()
        for line in lines:
            if line.startswith('pyunicore') or line.startswith('curl'):
                parts = line.split()
                if len(parts) >= 3:
                    name = parts[0]
                    try:
                        t = float(parts[1])
                        pi = float(parts[2])
                        res[name] = {'time': t, 'pi': pi}
                    except ValueError:
                        pass
    return res

def run_and_capture(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return p.stdout
    except Exception as e:
        print(f"Błąd uruchamiania {' '.join(cmd)}: {e}", file=sys.stderr)
        return None

def save_json(obj, path):
    with open(path, 'w') as f:
        json.dump(obj, f, indent=2)

def plot_results(scaling: dict, comparison: dict, outdir='plots'):
    try:
        import matplotlib.pyplot as plt
    except Exception:
        print('Zainstaluj matplotlib: pip install matplotlib', file=sys.stderr)
        return

    os.makedirs(outdir, exist_ok=True)

    if scaling:
        ns = sorted(scaling.keys())
        times = [scaling[n] for n in ns]
        base = scaling.get(min(ns), times[0])

        plt.figure()
        plt.bar([str(n) for n in ns], times)
        plt.xlabel('Liczba jobów')
        plt.ylabel('Czas (s)')
        plt.title('Skalowanie: czas wykonania')
        path1 = os.path.join(outdir, 'scaling_time.png')
        plt.savefig(path1)
        print('Zapisano:', path1)

        plt.figure()
        speedups = [base / t if t>0 else 0 for t in times]
        plt.plot(ns, speedups, marker='o')
        plt.xlabel('Liczba jobów')
        plt.ylabel('Speedup')
        plt.title('Skalowanie: speedup względem najmniejszej liczby jobów')
        path2 = os.path.join(outdir, 'scaling_speedup.png')
        plt.savefig(path2)
        print('Zapisano:', path2)

    if comparison:
        names = list(comparison.keys())
        times = [comparison[n]['time'] for n in names]
        pis = [comparison[n]['pi'] for n in names]

        plt.figure()
        plt.bar(names, times)
        plt.xlabel('Metoda')
        plt.ylabel('Czas (s)')
        plt.title('Porównanie: czas wykonania')
        path3 = os.path.join(outdir, 'comparison_time.png')
        plt.savefig(path3)
        print('Zapisano:', path3)

        plt.figure()
        plt.bar(names, pis)
        plt.xlabel('Metoda')
        plt.ylabel('PI')
        plt.title('Porównanie: wartość PI')
        path4 = os.path.join(outdir, 'comparison_pi.png')
        plt.savefig(path4)
        print('Zapisano:', path4)

def main():
    p = argparse.ArgumentParser(description='Sparuj wyniki eksperymentów i wygeneruj wykresy')
    p.add_argument('--scaling', help='Plik ze stdout z experiment_scaling.py')
    p.add_argument('--comparison', help='Plik ze stdout z experiment_comparison.py')
    p.add_argument('--run', action='store_true', help='Spróbuj uruchomić skrypty i zebrać wyniki (może wymagać środowiska)')
    args = p.parse_args()

    scaling_stdout = ''
    comparison_stdout = ''

    if args.run:
        print('Uruchamiam experiment_scaling.py')
        o = run_and_capture(['python3', 'experiment_scaling.py'])
        if o is None:
            print('Nie udało się uruchomić experiment_scaling.py', file=sys.stderr)
        else:
            scaling_stdout = o

        print('Uruchamiam experiment_comparison.py')
        o2 = run_and_capture(['python3', 'experiment_comparison.py'])
        if o2 is None:
            print('Nie udało się uruchomić experiment_comparison.py', file=sys.stderr)
        else:
            comparison_stdout = o2

    if args.scaling:
        with open(args.scaling) as f:
            scaling_stdout = f.read()
    if args.comparison:
        with open(args.comparison) as f:
            comparison_stdout = f.read()

    scaling = parse_scaling(scaling_stdout) if scaling_stdout else {}
    comparison = parse_comparison(comparison_stdout) if comparison_stdout else {}

    # Save parsed JSON for review
    if scaling:
        save_json(scaling, 'scaling_results.json')
        print('Zapisano: scaling_results.json')
    if comparison:
        save_json(comparison, 'comparison_results.json')
        print('Zapisano: comparison_results.json')

    plot_results(scaling, comparison)

if __name__ == '__main__':
    main()
