import argparse
import random
import time


def merge_sort(values):
    if len(values) <= 1:
        return values

    # Dzielimy tablicę rekurencyjnie aż do jednoelementowych fragmentów.
    middle = len(values) // 2
    left = merge_sort(values[:middle])
    right = merge_sort(values[middle:])

    # Scalanie dwóch już posortowanych połówek.
    merged = []
    left_index = 0
    right_index = 0

    while left_index < len(left) and right_index < len(right):
        if left[left_index] <= right[right_index]:
            merged.append(left[left_index])
            left_index += 1
        else:
            merged.append(right[right_index])
            right_index += 1

    merged.extend(left[left_index:])
    merged.extend(right[right_index:])
    return merged


def build_input(size, seed):
    rng = random.Random(seed)
    return [rng.randint(0, 1_000_000) for _ in range(size)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["noop", "sleep", "sort"], default="sort")
    parser.add_argument("--size", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--sleep", type=float, default=0.25)
    args = parser.parse_args()

    start = time.perf_counter()
    if args.mode == "noop":
        sorted_values = []
        is_sorted = True
    elif args.mode == "sleep":
        # Tryb pomocniczy do testowania narzutu frameworka bez pracy CPU.
        time.sleep(args.sleep)
        sorted_values = []
        is_sorted = True
    else:
        # Główna ścieżka benchmarku: generujemy dane i sortujemy je lokalnie.
        values = build_input(args.size, args.seed)
        sorted_values = merge_sort(values)
        is_sorted = sorted_values == sorted(values)
    elapsed = time.perf_counter() - start

    print("===== BENCHMARK RESULT =====", flush=True)
    print(f"MODE = {args.mode}", flush=True)
    print(f"SIZE = {args.size}", flush=True)
    print(f"SEED = {args.seed}", flush=True)
    print(f"SLEEP = {args.sleep}", flush=True)
    print(f"CHECKSUM = {sum(sorted_values) if sorted_values else 0}", flush=True)
    print(f"IS_SORTED = {is_sorted}", flush=True)
    print(f"JOB_TIME = {elapsed:.6f}", flush=True)
    print("============================", flush=True)


if __name__ == "__main__":
    main()