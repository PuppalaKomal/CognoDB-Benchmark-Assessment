"""
Dataset Ingestion & Upload Tool with Graphical UI

Features:
- GUI Popup Window with 'Upload Dataset' and 'Have Dataset' buttons.
- Supports manual upload of CSV, TSV, TXT, and GZ edge list files.
- Automatically processes nodes, assigns categorical group IDs, and creates:
  dataset/nodes.csv, dataset/edges.csv, dataset/sample.csv, dataset/manifest.json.
- Also supports non-interactive CLI flags for automation.

Usage:
    python dataset/import_custom_dataset.py                    # Launches the GUI Popup
    python dataset/import_custom_dataset.py --file data.csv    # CLI Mode
"""

import argparse
import csv
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

# Paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = PROJECT_ROOT / "dataset"
SAMPLE_OUT = DATASET_DIR / "sample.csv"
NODES_OUT = DATASET_DIR / "nodes.csv"
EDGES_OUT = DATASET_DIR / "edges.csv"
MANIFEST_OUT = DATASET_DIR / "manifest.json"
N_GROUPS = 20


def group_for(node_id: str) -> int:
    h = hashlib.md5(str(node_id).encode()).hexdigest()
    return int(h, 16) % N_GROUPS


def save_processed_dataset(edges: list, nodes: set = None, source_desc: str = "Custom Upload"):
    """Writes nodes.csv, edges.csv, sample.csv, and manifest.json"""
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    if nodes is None:
        nodes = set()
        for s, d in edges:
            nodes.add(s)
            nodes.add(d)

    # 1. Write sample.csv
    with open(SAMPLE_OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst"])
        for s, d in edges:
            w.writerow([s, d])

    # 2. Write nodes.csv
    with open(NODES_OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "group"])
        for n in sorted(nodes):
            w.writerow([n, group_for(n)])

    # 3. Write edges.csv
    with open(EDGES_OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst"])
        for s, d in edges:
            w.writerow([s, d])

    # 4. Write manifest.json
    manifest = {
        "source": source_desc,
        "sampling_method": "Imported via import_custom_dataset.py",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "n_groups": N_GROUPS,
        "prepared_at_unix": int(time.time()),
    }
    with open(MANIFEST_OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return len(nodes), len(edges)


def import_from_edge_file(file_path: Path, delimiter: str = None, has_header: bool = None, max_edges: int = None):
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    edges = []
    nodes = set()

    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        sample_lines = [f.readline() for _ in range(5)]
        f.seek(0)

        # Detect delimiter if not given
        if delimiter is None:
            first_line = sample_lines[0] if sample_lines else ""
            if "," in first_line:
                delimiter = ","
            elif "\t" in first_line:
                delimiter = "\t"
            else:
                delimiter = None  # whitespace split

        # Detect header
        if has_header is None and sample_lines:
            first = sample_lines[0].lower()
            if "src" in first or "source" in first or "from" in first or "start" in first:
                has_header = True
            else:
                has_header = False

        reader = f
        if has_header:
            next(reader, None)

        for line in reader:
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            if delimiter:
                parts = line.split(delimiter)
            else:
                parts = line.split()

            if len(parts) >= 2:
                src, dst = parts[0].strip(), parts[1].strip()
                edges.append((src, dst))
                nodes.add(src)
                nodes.add(dst)

                if max_edges and len(edges) >= max_edges:
                    break

    return save_processed_dataset(edges, nodes, source_desc=f"Imported file: {file_path.name}")


def check_existing_dataset():
    """Checks if nodes.csv and edges.csv exist and returns counts."""
    if NODES_OUT.exists() and EDGES_OUT.exists():
        with open(NODES_OUT, "r", encoding="utf-8") as f:
            node_count = max(0, sum(1 for _ in f) - 1)
        with open(EDGES_OUT, "r", encoding="utf-8") as f:
            edge_count = max(0, sum(1 for _ in f) - 1)
        return True, node_count, edge_count
    return False, 0, 0


def launch_gui():
    """Renders the graphical popup window."""
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("Tkinter is not available in this environment. Falling back to console mode.")
        interactive_console()
        return

    root = tk.Tk()
    root.title("CognoDB Benchmark - Dataset Manager")
    root.geometry("520x380")
    root.resizable(False, False)

    # Styling colors
    BG_COLOR = "#0f172a"      # Dark slate
    CARD_COLOR = "#1e293b"    # Navy card
    TEXT_COLOR = "#f8fafc"    # Light text
    MUTED_TEXT = "#94a3b8"    # Gray text
    PRIMARY_COLOR = "#3b82f6" # Blue
    SUCCESS_COLOR = "#10b981" # Emerald Green
    ACCENT_COLOR = "#6366f1"  # Indigo

    root.configure(bg=BG_COLOR)

    # Frame container
    main_frame = tk.Frame(root, bg=BG_COLOR, padx=25, pady=20)
    main_frame.pack(fill="both", expand=True)

    # Header
    title_lbl = tk.Label(
        main_frame,
        text="📊 Dataset Ingestion Manager",
        font=("Segoe UI", 16, "bold"),
        fg=TEXT_COLOR,
        bg=BG_COLOR,
    )
    title_lbl.pack(pady=(0, 5))

    desc_lbl = tk.Label(
        main_frame,
        text="Choose how you want to configure your benchmark dataset:",
        font=("Segoe UI", 10),
        fg=MUTED_TEXT,
        bg=BG_COLOR,
    )
    desc_lbl.pack(pady=(0, 18))

    # Status Message Box
    status_var = tk.StringVar()
    has_ds, n_nodes, n_edges = check_existing_dataset()
    if has_ds:
        status_var.set(f"Current Ready Dataset: {n_nodes:,} nodes | {n_edges:,} edges")
    else:
        status_var.set("Status: No dataset currently prepared.")

    status_lbl = tk.Label(
        main_frame,
        textvariable=status_var,
        font=("Segoe UI", 9, "italic"),
        fg="#38bdf8",
        bg=CARD_COLOR,
        padx=12,
        pady=8,
        relief="groove",
        bd=1,
    )
    status_lbl.pack(fill="x", pady=(0, 20))

    # Button Action: Upload Dataset
    def on_upload_click():
        file_path = filedialog.askopenfilename(
            title="Select Custom Dataset (Edge List)",
            filetypes=[
                ("Data Files (*.csv, *.txt, *.tsv)", "*.csv *.txt *.tsv *.gz"),
                ("CSV Files (*.csv)", "*.csv"),
                ("Text / TSV Files (*.txt, *.tsv)", "*.txt *.tsv"),
                ("All Files (*.*)", "*.*"),
            ],
        )
        if not file_path:
            return

        try:
            nodes_cnt, edges_cnt = import_from_edge_file(Path(file_path))
            status_var.set(f"Loaded: {nodes_cnt:,} nodes | {edges_cnt:,} edges")
            messagebox.showinfo(
                "Upload Successful!",
                f"Successfully uploaded and processed dataset!\n\n"
                f"• Source: {Path(file_path).name}\n"
                f"• Nodes: {nodes_cnt:,}\n"
                f"• Edges: {edges_cnt:,}\n\n"
                f"Files written to dataset/ folder and ready for benchmark.",
            )
        except Exception as err:
            messagebox.showerror("Upload Failed", f"Error processing file:\n{err}")

    # Button Action: Have Dataset
    def on_have_dataset_click():
        ready, nodes_cnt, edges_cnt = check_existing_dataset()
        if ready:
            messagebox.showinfo(
                "Dataset Ready",
                f"Your benchmark dataset is already prepared and ready to go!\n\n"
                f"• Node Count: {nodes_cnt:,}\n"
                f"• Edge Count: {edges_cnt:,}\n"
                f"• Files: dataset/nodes.csv & dataset/edges.csv\n\n"
                f"You can now run:\npython scripts/run_all.py --platform cognodb",
            )
        else:
            ans = messagebox.askyesno(
                "No Dataset Found",
                "No existing dataset was found in the dataset/ folder.\n\n"
                "Would you like to generate a fast synthetic dataset right now?",
            )
            if ans:
                on_synthetic_click()

    # Button Action: Synthetic Dataset
    def on_synthetic_click():
        try:
            from download_dataset import generate_synthetic
            generate_synthetic(10000, seed=42, out_path=SAMPLE_OUT)
            from prepare_dataset import main as prep_main
            prep_main()
            ready, nodes_cnt, edges_cnt = check_existing_dataset()
            status_var.set(f"Generated: {nodes_cnt:,} nodes | {edges_cnt:,} edges")
            messagebox.showinfo(
                "Synthetic Dataset Generated",
                f"Generated synthetic graph with {nodes_cnt:,} nodes and {edges_cnt:,} edges!\nReady for benchmark.",
            )
        except Exception as err:
            messagebox.showerror("Error", f"Failed generating synthetic dataset:\n{err}")

    # Button 1: Upload Dataset
    btn_upload = tk.Button(
        main_frame,
        text="📁  Upload Dataset (Manual)",
        font=("Segoe UI", 11, "bold"),
        bg=PRIMARY_COLOR,
        fg="white",
        activebackground="#2563eb",
        activeforeground="white",
        cursor="hand2",
        relief="flat",
        pady=9,
        command=on_upload_click,
    )
    btn_upload.pack(fill="x", pady=5)

    # Button 2: Have Dataset
    btn_have = tk.Button(
        main_frame,
        text="✅  Have Dataset (Verify Existing)",
        font=("Segoe UI", 11, "bold"),
        bg=SUCCESS_COLOR,
        fg="white",
        activebackground="#059669",
        activeforeground="white",
        cursor="hand2",
        relief="flat",
        pady=9,
        command=on_have_dataset_click,
    )
    btn_have.pack(fill="x", pady=5)

    # Button 3: Instant Synthetic Generator
    btn_synth = tk.Button(
        main_frame,
        text="⚡  Generate Synthetic Dataset (Instant)",
        font=("Segoe UI", 10),
        bg=CARD_COLOR,
        fg=TEXT_COLOR,
        activebackground="#334155",
        activeforeground="white",
        cursor="hand2",
        relief="groove",
        bd=1,
        pady=6,
        command=on_synthetic_click,
    )
    btn_synth.pack(fill="x", pady=(8, 0))

    # Center window on screen
    root.update_idletasks()
    x = (root.winfo_screenwidth() // 2) - (520 // 2)
    y = (root.winfo_screenheight() // 2) - (380 // 2)
    root.geometry(f"520x380+{x}+{y}")

    root.mainloop()


def interactive_console():
    """Fallback interactive console when GUI is not available."""
    print("=" * 60)
    print(" Dataset Ingestion & Upload Helper")
    print("=" * 60)
    print("1. [Upload Dataset] Upload/import a custom dataset file")
    print("2. [Have Dataset] Check/verify currently prepared dataset")
    print("3. Generate a fast synthetic dataset")
    print("4. Exit")
    print("=" * 60)

    try:
        choice = input("Select an option [1-4]: ").strip()
    except (KeyboardInterrupt, EOFError):
        return

    if choice == "1":
        f = input("Enter path to dataset file: ").strip().strip('"').strip("'")
        if f and Path(f).exists():
            n, e = import_from_edge_file(Path(f))
            print(f"Success! Loaded {n:,} nodes and {e:,} edges.")
        else:
            print("File not found.")
    elif choice == "2":
        ready, n, e = check_existing_dataset()
        if ready:
            print(f"Dataset is ready: {n:,} nodes, {e:,} edges.")
        else:
            print("No dataset currently found in dataset/.")
    elif choice == "3":
        from download_dataset import generate_synthetic
        generate_synthetic(10000, seed=42, out_path=SAMPLE_OUT)
        from prepare_dataset import main as prep_main
        prep_main()


def main():
    ap = argparse.ArgumentParser(description="Dataset Ingestion & Upload Tool")
    ap.add_argument("--file", help="Path to custom edge list file (CSV, TSV, TXT)")
    ap.add_argument("--nodes-file", help="Path to custom nodes file")
    ap.add_argument("--edges-file", help="Path to custom edges file")
    ap.add_argument("--delimiter", help="Delimiter used in edge file (default: autodetect)")
    ap.add_argument("--has-header", action="store_true", default=None, help="Force header skipping")
    ap.add_argument("--max-edges", type=int, default=None, help="Limit number of edges imported")
    ap.add_argument("--synthetic", action="store_true", help="Generate synthetic dataset")
    ap.add_argument("--target-edges", type=int, default=10000, help="Target edge count for synthetic generation")
    ap.add_argument("--cli", action="store_true", help="Force console mode instead of GUI popup")
    args = ap.parse_args()

    if args.file:
        n, e = import_from_edge_file(Path(args.file), delimiter=args.delimiter, has_header=args.has_header, max_edges=args.max_edges)
        print(f"Imported {n:,} nodes and {e:,} edges from {args.file}")
    elif args.synthetic:
        from download_dataset import generate_synthetic
        generate_synthetic(args.target_edges, seed=42, out_path=SAMPLE_OUT)
        from prepare_dataset import main as prep_main
        prep_main()
    elif args.cli:
        interactive_console()
    else:
        # Default: open GUI popup window
        launch_gui()


if __name__ == "__main__":
    main()
