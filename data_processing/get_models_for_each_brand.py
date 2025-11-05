from pathlib import Path
import pandas as pd
import argparse


def main(output_path: str | None = None):
    # Resolve CSV path relative to this repo layout (same logic as populate_car_table)
    BASE_DIR = Path(__file__).resolve().parent.parent / "data_processing"
    possible_paths = [
        BASE_DIR / "data.csv",
        BASE_DIR / "cars.csv",
        BASE_DIR.parent / "dates" / "data.csv",
        BASE_DIR.parent / "dates" / "cars.csv",
    ]
    for p in possible_paths:
        if p.exists():
            DATA_PATH = p
            break
    else:
        raise FileNotFoundError("CSV not found. Checked: " + ", ".join(str(p) for p in possible_paths))

    # Read only brand and model columns for speed
    usecols = ["brand", "model"]
    df = pd.read_csv(DATA_PATH, usecols=usecols, dtype=str)

    # Normalize brand and model strings
    df["brand"] = df["brand"].fillna("Unknown").astype(str).str.strip()
    df["model"] = df["model"].fillna("Unknown").astype(str).str.strip()

    # Group by brand and collect unique models
    brands = sorted(df["brand"].str.lower().unique())

    lines: list[str] = []
    lines.append(f"Using CSV file: {DATA_PATH}")

    for b in brands:
        # show original capitalization by picking first occurrence
        display_brand = df.loc[df["brand"].str.lower() == b, "brand"].iloc[0]
        models = sorted(df.loc[df["brand"].str.lower() == b, "model"].unique())
        lines.append(f"\nbrand {display_brand}")
        for m in models:
            lines.append(m)

    lines.append("\nDone.")

    # If no output path provided, create a default file inside the repo under `out/`
    if not output_path:
        default_dir = Path(__file__).resolve().parent.parent / "out"
        default_dir.mkdir(parents=True, exist_ok=True)
        outp = default_dir / "models_by_brand.txt"
        outp.write_text("\n".join(lines), encoding="utf-8")
        print(f"No --out provided; wrote results to default file: {outp}")
    else:
        outp = Path(output_path)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text("\n".join(lines), encoding="utf-8")
        print(f"Wrote results to {outp}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="List models grouped by brand and optionally write to file")
    parser.add_argument("-o", "--out", help="Output file path. If omitted, prints to stdout.")
    args = parser.parse_args()
    main(args.out)
