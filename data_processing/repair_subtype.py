import pandas as pd
import psycopg2
from pathlib import Path

DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432"
}

def resolve_data_path() -> Path:
    BASE_DIR = Path(__file__).resolve().parent
    possible_paths = [
        BASE_DIR.parent / "dates" / "data.csv",
    ]
    for p in possible_paths:
        if p.exists():
            return p
    raise FileNotFoundError("CSV not found.")

def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)

def get_body_type(brand: str, model: str) -> str:
    # Exemplu simplificat
    if brand.lower() == "bmw":
        if "118" in model: return "Sedan"
        if "218" in model: return "Coupe"
    return "Hatchback"

def update_cars_from_csv(df: pd.DataFrame):
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    for _, row in df.iterrows():
        brand = row.get("brand")
        model = row.get("model")
        year = row.get("year")
        price = row.get("price_in_euro")
        body_type = get_body_type(brand, model)
        
        cur.execute("""
            UPDATE cars
            SET year = %s,
                price = %s,
                type = %s
            WHERE brand = %s AND model = %s
        """, (year, price, body_type, brand, model))
        
    conn.commit()
    cur.close()
    conn.close()
    print("Update terminat.")

if __name__ == "__main__":
    path = resolve_data_path()
    df = load_csv(path)
    update_cars_from_csv(df)
