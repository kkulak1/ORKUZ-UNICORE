import random
import time
import sys

def monte_carlo(n):
    inside = 0
    for _ in range(n):
        x = random.random()
        y = random.random()
        if x * x + y * y <= 1:
            inside += 1
    return inside

if __name__ == "__main__":
    N = 10_000_000
    start = time.time()
    inside = monte_carlo(N)
    pi = 4 * inside / N
    end = time.time()
    print("===== MONTE CARLO RESULT =====", flush=True)
    print(f"N = {N}", flush=True)
    print(f"PI = {pi}", flush=True)
    print(f"Time = {end - start:.2f} s", flush=True)
    print("================================", flush=True)
