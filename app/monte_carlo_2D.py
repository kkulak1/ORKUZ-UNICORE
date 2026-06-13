import argparse
import random
import time
import math


def monte_carlo_2d(samples, seed):
    rng = random.Random(seed)
    total = 0.0

    for _ in range(samples):
        # Losujemy punkty z jednostkowego kwadratu i sumujemy wartość funkcji.
        x = rng.random()
        y = rng.random()
        total += math.exp(-(x*x + y*y))

    # Średnia z próbek daje przybliżenie całki po obszarze.
    return total / samples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mc2d"], default="mc2d")
    parser.add_argument("--size", type=int, default=1_000_000)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    start = time.perf_counter()

    # Jeden przebieg Monte Carlo dla zadanej liczby próbek.
    result = monte_carlo_2d(args.size, args.seed)

    elapsed = time.perf_counter() - start

    print("===== BENCHMARK RESULT =====", flush=True)
    print(f"MODE = {args.mode}", flush=True)
    print(f"SIZE = {args.size}", flush=True)
    print(f"RESULT = {result}", flush=True)
    print(f"JOB_TIME = {elapsed:.6f}", flush=True)
    print("============================", flush=True)


if __name__ == "__main__":
    main()