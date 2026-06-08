from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np


def generate_plots(results):
    output_dir = Path(__file__).resolve().parent / "plots"
    output_dir.mkdir(parents=True, exist_ok=True)

    sizes = [str(entry["size"]) for entry in results["pyunicore"]]
    x = np.arange(len(sizes))
    width = 0.25  # Zmniejszamy szerokość, bo teraz mamy 3 słupki obok siebie

    # ----------------------------------------------------
    # WYKRES 1: Izolacja narzutu klienta (Czas rejestracji zadania)
    # ----------------------------------------------------
    plt.figure(figsize=(9, 5))
    py_sub = [e["submission_time"] for e in results["pyunicore"]]
    curl_sub = [e["submission_time"] for e in results["curl"]]

    plt.bar(x - width/2, py_sub, width, label='pyunicore (Connection Pooling)', color='#2ca02c')
    plt.bar(x + width/2, curl_sub, width, label='curl (Process Forking)', color='#d62728')

    plt.title("Porównanie czystego czasu rejestracji zadania (API Submission Latency)", fontsize=12, fontweight='bold', pad=15)
    plt.xlabel("Rozmiar danych wejściowych (N)", fontsize=10)
    plt.ylabel("Czas rejestracji [sekundy]", fontsize=10)
    plt.xticks(x, sizes)
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "01_czas_rejestracji_api.png", dpi=300)
    plt.close()

    # ----------------------------------------------------
    # WYKRES 2: Skala logarytmiczna - widoczność wszystkich składowych
    # ----------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    def draw_grouped_log(ax, data, title):
        sub = [e["submission_time"] for e in data]
        cpu = [e["sort_time"] for e in data]
        lag = [e["framework_lag"] for e in data]

        # Rysujemy 3 niezależne słupki obok siebie dla każdego N
        ax.bar(x - width, sub, width, label='Rejestracja (T_submit)', color='#ff7f0e')
        ax.bar(x, cpu, width, label='Obliczenia klastra (T_cpu)', color='#1f77b4')
        ax.bar(x + width, lag, width, label='Narzut sieci/kolejki (T_lag)', color='#7f7f7f')
        
        ax.set_yscale('log')  # <--- KLUCZOWA ZMIANA: Skala logarytmiczna
        ax.set_title(title, fontsize=11, fontweight='bold')
        ax.set_xlabel("Rozmiar danych (N)")
        ax.set_xticks(x)
        ax.set_xticklabels(sizes)
        ax.grid(True, which="both", linestyle='--', alpha=0.4)

    draw_grouped_log(ax1, results["pyunicore"], "Struktura czasu: pyunicore (Skala Logarytmiczna)")
    draw_grouped_log(ax2, results["curl"], "Struktura czasu: curl REST (Skala Logarytmiczna)")

    ax1.set_ylabel("Czas wykonania [sekundy] - Skala LOG", fontsize=11)
    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 0.96), ncol=3, fontsize=10)
    
    plt.suptitle("Analiza porównawcza struktur opóźnień w środowisku UNICORE", fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(output_dir / "02_struktura_czasu_skumulowana.png", dpi=300)
    plt.close()