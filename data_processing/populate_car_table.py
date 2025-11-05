import pandas as pd
import psycopg2
import json
import time
import io
from pathlib import Path
from typing import Optional

# === CONFIGURARE ===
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
        BASE_DIR / "data.csv",
        BASE_DIR / "cars.csv",
        BASE_DIR.parent / "dates" / "data.csv",
        BASE_DIR.parent / "dates" / "cars.csv",
    ]
    for p in possible_paths:
        if p.exists():
            return p
    raise FileNotFoundError("CSV not found. Checked: " + ", ".join(str(p) for p in possible_paths))


def load_and_clean_csv(path: Path) -> pd.DataFrame:
    print(f"Using CSV file: {path}")
    # Try common encodings and fall back to a safe replace-decoding if necessary.
    encodings = [None, "utf-8", "cp1252", "latin1"]
    df = None
    last_exc = None
    for enc in encodings:
        try:
            if enc is None:
                # let pandas try its default (usually utf-8)
                df = pd.read_csv(path)
            else:
                df = pd.read_csv(path, encoding=enc)
            if enc is not None and enc != "utf-8":
                print(f"Read CSV using encoding: {enc}")
            break
        except UnicodeDecodeError as e:
            last_exc = e
            print(f"Failed to read with encoding={enc}: {e}")
        except Exception as e:
            # Some other parsing error; remember and continue trying other encodings
            last_exc = e
            # don't spam with every parsing warning; only show if all fail
            # but log a brief note for debugging
            print(f"Error reading CSV with encoding={enc}: {e}")

    if df is None:
        # As a last resort, decode the file replacing invalid bytes and parse from string.
        print("All standard encodings failed; attempting to decode with replacement and parse CSV.")
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8", errors="replace")
        df = pd.read_csv(io.StringIO(text))

    # Coerce numeric columns
    numeric_cols = ["year", "price_in_euro", "mileage_in_km", "power_kw", "power_ps"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col].astype(str).str.replace(",", ".", regex=False), errors="coerce")

    # Normalize string columns
    for c in ["brand", "model", "fuel_type", "transmission_type", "offer_description"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()

    return df


def get_body_type(brand: str, model: str) -> Optional[str]:
    """Determine vehicle body `type` (SUV, Sedan, Coupe, etc.) from brand and model.

    Returns a single string with the body type or None if unknown. The CSV's
    `fuel_type` is used as `subtype` elsewhere and is not handled here.
    """
    lower_model = (model or "").lower()
    lower_brand = (brand or "").lower()

    if (lower_brand == "alfa-romeo"):
        if lower_model in ["Alfa Romeo Giulia".lower(),
                           "Alfa Romeo 159".lower(),
                           "Alfa Romeo 166".lower(),
                           "Alfa Romeo Alfa 6".lower(),
                           "Alfa Romeo 164".lower(),
                           "Alfa Romeo 155".lower(),
                           "Alfa Romeo 156".lower()]:
            return "Sedan"
        elif lower_model in ["Alfa Romeo Giulietta".lower(),
                             "Alfa Romeo MiTo".lower(),
                             "Alfa Romeo 145".lower(),
                             "Alfa Romeo 146".lower(),
                             "Alfa Romeo 147".lower()]:
            return "Hatchback"
        elif lower_model in ["Alfa Romeo Tonale".lower(),
                             "Alfa Romeo Stelvio".lower()]:
            return "SUV"
        elif lower_model in ["Alfa Romeo Sportwagon".lower()]:
            return "Wagon"
        elif lower_model in ["Alfa Romeo Spider".lower()]:
            return "Cabrio"
        elif lower_model in ["Alfa Romeo 4C".lower(),
                             "Alfa Romeo GT".lower(),
                             "Alfa Romeo GTV".lower(),
                             "Alfa Romeo Brera".lower(),
                             "Alfa Romeo 8C".lower()]:
            return "Coupe"
    elif lower_brand == "aston-martin":
        if lower_model in ["Aston Martin DB11".lower(),
                           "Aston Martin V8".lower(),
                           "Aston Martin Vantage".lower(),
                           "Aston Martin DBS".lower(),
                           "Aston Martin DB9".lower(),
                           "Aston Martin DB7".lower(),
                           "Aston Martin Vanquish".lower(),
                           "Aston Martin Virage".lower()]:
            return "Coupe"
        if lower_model in ["Aston Martin DBX".lower()]:
            return "SUV"
        if lower_model in ["Aston Martin Lagonda".lower(),
                           "Aston Martin Rapide".lower()]:
            return "Sedan"
    elif lower_brand == "audi":
    # Sedan
        if lower_model in ["Audi A4".lower(),
                        "Audi A6".lower(),
                        "Audi A8".lower(),
                        "Audi A7".lower(),
                        "Audi S4".lower(),
                        "Audi S6".lower(),
                        "Audi S7".lower(),
                        "Audi S8".lower(),
                        "Audi RS4".lower(),
                        "Audi RS6".lower(),
                        "Audi RS7".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Audi A1".lower(),
                            "Audi A2".lower(),
                            "Audi A3".lower(),
                            "Audi S3".lower(),
                            "Audi RS3".lower(),
                            "Audi S1".lower()]:
            return "Hatchback"
        
        # Coupe / Sports Car
        elif lower_model in ["Audi TT".lower(),
                            "Audi TTS".lower(),
                            "Audi TT RS".lower(),
                            "Audi R8".lower(),
                            "Audi A5".lower(),
                            "Audi S5".lower(),
                            "Audi RS5".lower(),
                            "Audi A5".lower(),
                            "Audi e-tron GT".lower()]:
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Audi Q2".lower(),
                            "Audi Q3".lower(),
                            "Audi Q4 e-tron".lower(),
                            "Audi Q5".lower(),
                            "Audi SQ5".lower(),
                            "Audi Q7".lower(),
                            "Audi SQ7".lower(),
                            "Audi Q8".lower(),
                            "Audi SQ8".lower(),
                            "Audi RS Q3".lower(),
                            "Audi RS Q8".lower(),
                            "Audi Q8 e-tron".lower(),
                            "Audi e-tron".lower()]:
            return "SUV"
        
        # Wagon / Estate / Allroad
        elif lower_model in ["Audi A4 allroad".lower(),
                            "Audi A6 allroad".lower(),
                            "Audi A4 allroad".lower(),
                            "Audi Allroad".lower()]:
            return "Wagon"
        
        # Cabrio / Convertible
        elif lower_model in ["Audi Cabriolet".lower()]:
            return "Cabrio"
    elif lower_brand == "bentley":
        # Sedan
        if lower_model in ["Bentley Arnage".lower(),
                        "Bentley Flying Spur".lower(),
                        "Bentley Mulsanne".lower(),
                        "Bentley Turbo R".lower()]:
            return "Sedan"
        
        # Coupe / Grand Tourer
        elif lower_model in ["Bentley Continental".lower(),
                            "Bentley Continental GT".lower()]:
            return "Coupe"
        
        # Cabrio / Convertible
        elif lower_model in ["Bentley Azure".lower(),
                            "Bentley Continental GTC".lower()]:
            return "Cabrio"
        
        # SUV
        elif lower_model in ["Bentley Bentayga".lower()]:
            return "SUV"
        
        # Coupe (luxury 2-door)
        elif lower_model in ["Bentley Brooklands".lower()]:
            return "Coupe"
    elif lower_brand == "bmw":
        # Sedan
        if lower_model in ["BMW 114".lower(), "BMW 116".lower(), "BMW 118".lower(), "BMW 120".lower(),
                        "BMW 123".lower(), "BMW 125".lower(), "BMW 130".lower(), "BMW 140".lower(),
                        "BMW 316".lower(), "BMW 318".lower(), "BMW 320".lower(), "BMW 323".lower(),
                        "BMW 325".lower(), "BMW 328".lower(), "BMW 330".lower(), "BMW 335".lower(),
                        "BMW 340".lower(), "BMW 518".lower(), "BMW 520".lower(), "BMW 523".lower(),
                        "BMW 525".lower(), "BMW 528".lower(), "BMW 530".lower(), "BMW 535".lower(),
                        "BMW 540".lower(), "BMW 545".lower(), "BMW 550".lower(), "BMW 725".lower(),
                        "BMW 728".lower(), "BMW 730".lower(), "BMW 735".lower(), "BMW 740".lower(),
                        "BMW 745".lower(), "BMW 750".lower(), "BMW 760".lower(), "BMW M550".lower(),
                        "BMW Active Hybrid 3".lower(), "BMW Active Hybrid 7".lower()]:
            return "Sedan"
        
        # Coupe / Sports Car
        elif lower_model in ["BMW 1er M Coupé".lower(), "BMW 128".lower(), "BMW 135".lower(),
                            "BMW 218".lower(), "BMW 220".lower(), "BMW 223".lower(), "BMW 225".lower(),
                            "BMW 228".lower(), "BMW 230".lower(), "BMW 235".lower(), "BMW 240".lower(),
                            "BMW 418".lower(), "BMW 420".lower(), "BMW 425".lower(), "BMW 428".lower(),
                            "BMW 430".lower(), "BMW 435".lower(), "BMW 440".lower(), "BMW 620".lower(),
                            "BMW 630".lower(), "BMW 635".lower(), "BMW 640".lower(), "BMW 645".lower(),
                            "BMW 650".lower(), "BMW 840".lower(), "BMW 850".lower(), "BMW M1".lower(),
                            "BMW M2".lower(), "BMW M3".lower(), "BMW M4".lower(), "BMW M5".lower(),
                            "BMW M6".lower(), "BMW M8".lower(), "BMW M850".lower(), "BMW i8".lower()]:
            return "Coupe"
        
        # SUV / SAV / Crossover
        elif lower_model in ["BMW X1".lower(), "BMW X2".lower(), "BMW X2 M".lower(), "BMW X3".lower(),
                            "BMW X3 M".lower(), "BMW X4".lower(), "BMW X4 M".lower(), "BMW X5".lower(),
                            "BMW X5 M".lower(), "BMW X6".lower(), "BMW X6 M".lower(), "BMW X7".lower(),
                            "BMW X7 M".lower(), "BMW XM".lower(), "BMW iX".lower(), "BMW iX1".lower(),
                            "BMW iX3".lower()]:
            return "SUV"
        
        # Cabrio / Convertible / Roadster
        elif lower_model in ["BMW Z3".lower(), "BMW Z3 M".lower(), "BMW Z4".lower(), "BMW Z4 M".lower(),
                            "BMW Z8".lower()]:
            return "Cabrio"
        
        # Hatchback / Compact
        elif lower_model in ["BMW i3".lower()]:
            return "Hatchback"
    elif lower_brand == "cadillac":
        # Sedan
        if lower_model in ["Cadillac ATS".lower(),
                        "Cadillac BLS".lower(),
                        "Cadillac CT6".lower(),
                        "Cadillac CTS".lower(),
                        "Cadillac Eldorado".lower(),
                        "Cadillac STS".lower(),
                        "Cadillac Seville".lower()]:
            return "Sedan"
        
        # SUV / Crossover
        elif lower_model in ["Cadillac Escalade".lower(),
                            "Cadillac SRX".lower(),
                            "Cadillac XT4".lower(),
                            "Cadillac XT5".lower(),
                            "Cadillac XT6".lower()]:
            return "SUV"
    elif lower_brand == "chevrolet":
        # Sedan
        if lower_model in ["Chevrolet Aveo".lower(),
                        "Chevrolet Cruze".lower(),
                        "Chevrolet Kalos".lower(),
                        "Chevrolet Orlando".lower(),
                        "Chevrolet Spark".lower()]:
            return "Sedan"
        
        # Coupe / Sports Car
        elif lower_model in ["Chevrolet Camaro".lower(),
                            "Chevrolet Corvette".lower()]:
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Chevrolet Blazer".lower(),
                            "Chevrolet Captiva".lower(),
                            "Chevrolet Suburban".lower(),
                            "Chevrolet Tahoe".lower(),
                            "Chevrolet Trailblazer".lower(),
                            "Chevrolet Trax".lower()]:
            return "SUV"
        
        # Pickup / Truck
        elif lower_model in ["Chevrolet 2500".lower(),
                            "Chevrolet C1500".lower(),
                            "Chevrolet Colorado".lower(),
                            "Chevrolet Silverado".lower()]:
            return "Pickup"
        
        # Van / Minivan
        elif lower_model in ["Chevrolet Chevy Van".lower(),
                            "Chevrolet Express".lower()]:
            return "Van"
        
        # Hatchback / Compact
        elif lower_model in ["Chevrolet Bolt".lower(),
                            "Chevrolet Matiz".lower()]:
            return "Hatchback"
    elif lower_brand == "chrysler":
        # Sedan
        if lower_model in ["Chrysler 200".lower()]:
            return "Sedan"
        
        # Van / Minivan
        elif lower_model in ["Chrysler Pacifica".lower(),
                            "Chrysler Ram Van".lower()]:
            return "Van"
    elif lower_brand == "citroen":
        # Sedan
        if lower_model in ["Citroen C-Elysée".lower(),
                        "Citroen C5".lower(),
                        "Citroen C6".lower(),
                        "Citroen E-C4 X".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Citroen Ami".lower(),
                            "Citroen C1".lower(),
                            "Citroen C2".lower(),
                            "Citroen C3".lower(),
                            "Citroen C4".lower(),
                            "Citroen DS3".lower(),
                            "Citroen DS4".lower(),
                            "Citroen E-C4 Electric".lower(),
                            "Citroen DS".lower()]:
            return "Hatchback"
        
        # Coupe / Cabrio
        elif lower_model in []:  # Citroën nu are coupe/roadster în lista dată
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Citroen C-Crosser".lower(),
                            "Citroen C3 Aircross".lower(),
                            "Citroen C4 Aircross".lower(),
                            "Citroen C4 Cactus".lower(),
                            "Citroen C5 Aircross".lower()]:
            return "SUV"
        
        # Wagon / Estate / MPV
        elif lower_model in ["Citroen C3 Picasso".lower(),
                            "Citroen C4 Picasso".lower(),
                            "Citroen C4 SpaceTourer".lower(),
                            "Citroen Grand C4 Picasso".lower(),
                            "Citroen Grand C4 SpaceTourer".lower(),
                            "Citroen Xantia".lower(),
                            "Citroen Xsara".lower(),
                            "Citroen Xsara Picasso".lower()]:
            return "Wagon"
        
        # Van / Minivan / Commercial
        elif lower_model in ["Citroen Berlingo".lower(),
                            "Citroen C35".lower(),
                            "Citroen C8".lower(),
                            "Citroen Jumper".lower(),
                            "Citroen Jumpy".lower(),
                            "Citroen Nemo".lower(),
                            "Citroen Spacetourer".lower()]:
            return "Van"
    elif lower_brand == "dacia":
        # Sedan
        if lower_model in ["Dacia Logan".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Dacia Sandero".lower(),
                            "Dacia Spring".lower()]:
            return "Hatchback"
        
        # SUV / Crossover
        elif lower_model in ["Dacia Duster".lower()]:
            return "SUV"
        
        # Wagon / Estate / MPV
        elif lower_model in ["Dacia Dokker".lower(),
                            "Dacia Jogger".lower(),
                            "Dacia Lodgy".lower()]:
            return "Wagon"
        
        # Pickup
        elif lower_model in ["Dacia Pick Up".lower()]:
            return "Pickup"


    elif lower_brand == "daewoo":
        # Sedan
        if lower_model in ["Daewoo Espero".lower(),
                        "Daewoo Evanda".lower(),
                        "Daewoo Lanos".lower(),
                        "Daewoo Nubira".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Daewoo Kalos".lower(),
                            "Daewoo Lacetti".lower(),
                            "Daewoo Matiz".lower()]:
            return "Hatchback"
        
        # Wagon / MPV
        elif lower_model in ["Daewoo Rezzo".lower(),
                            "Daewoo Tacuma".lower()]:
            return "Wagon"
    elif lower_brand == "daihatsu":
        # Sedan
        if lower_model in ["Daihatsu Applause".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Daihatsu Charade".lower(),
                            "Daihatsu Cuore".lower(),
                            "Daihatsu Move".lower(),
                            "Daihatsu Sirion".lower(),
                            "Daihatsu Trevis".lower(),
                            "Daihatsu YRV".lower()]:
            return "Hatchback"
        
        # Coupe / Cabrio
        elif lower_model in ["Daihatsu Copen".lower()]:
            return "Cabrio"
        
        # SUV / Crossover
        elif lower_model in ["Daihatsu Terios".lower()]:
            return "SUV"
        
        # Wagon / MPV
        elif lower_model in ["Daihatsu Materia".lower()]:
            return "Wagon"


    elif lower_brand == "dodge":
        # Sedan
        if lower_model in ["Dodge Avenger".lower(),
                        "Dodge Caliber".lower(),
                        "Dodge Charger".lower()]:
            return "Sedan"
        
        # Coupe / Sports Car
        elif lower_model in ["Dodge Challenger".lower()]:
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Dodge Durango".lower(),
                            "Dodge Journey".lower(),
                            "Dodge Nitro".lower()]:
            return "SUV"
        
        # Van / Minivan
        elif lower_model in ["Dodge Grand Caravan".lower()]:
            return "Van"
        
        # Pickup / Truck
        elif lower_model in ["Dodge RAM".lower()]:
            return "Pickup"
    elif lower_brand == "ferrari":
        # Coupe / Sports Car
        if lower_model in ["Ferrari 296".lower(),
                        "Ferrari 348".lower(),
                        "Ferrari 360".lower(),
                        "Ferrari 430 Scuderia".lower(),
                        "Ferrari 456".lower(),
                        "Ferrari 458".lower(),
                        "Ferrari 488".lower(),
                        "Ferrari 512".lower(),
                        "Ferrari 550".lower(),
                        "Ferrari 575".lower(),
                        "Ferrari 599".lower(),
                        "Ferrari 612".lower(),
                        "Ferrari 812".lower(),
                        "Ferrari F12".lower(),
                        "Ferrari F355".lower(),
                        "Ferrari F430".lower(),
                        "Ferrari F8 Tributo".lower(),
                        "Ferrari FF".lower(),
                        "Ferrari GTC4 Lusso".lower(),
                        "Ferrari Mondial".lower(),
                        "Ferrari Roma".lower(),
                        "Ferrari SF90 Stradale".lower()]:
            return "Coupe"
        
        # Cabrio / Convertible
        elif lower_model in ["Ferrari California".lower(),
                            "Ferrari F8 Spider".lower(),
                            "Ferrari Portofino".lower(),
                            "Ferrari SF90 Spider".lower()]:
            return "Cabrio"


    elif lower_brand == "fiat":
        # Sedan
        if lower_model in ["Fiat Croma".lower(),
                        "Fiat Linea".lower(),
                        "Fiat Tipo".lower(),
                        "Fiat Ulysse".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Fiat 500".lower(),
                            "Fiat 500L".lower(),
                            "Fiat 500X".lower(),
                            "Fiat 500e".lower(),
                            "Fiat 595 Abarth".lower(),
                            "Fiat Bravo".lower(),
                            "Fiat Grande Punto".lower(),
                            "Fiat New Panda".lower(),
                            "Fiat Panda".lower(),
                            "Fiat Punto".lower(),
                            "Fiat Punto Evo".lower(),
                            "Fiat Sedici".lower(),
                            "Fiat Stilo".lower(),
                            "Fiat Seicento".lower()]:
            return "Hatchback"
        
        # Cabrio / Convertible
        elif lower_model in ["Fiat 124 Spider".lower(),
                            "Fiat 500C".lower()]:
            return "Cabrio"
        
        # SUV / Crossover
        elif lower_model in ["Fiat Freemont".lower(),
                            "Fiat 500X".lower(),
                            "Fiat Sedici".lower()]:
            return "SUV"
        
        # Van / Minivan / Wagon
        elif lower_model in ["Fiat Doblo".lower(),
                            "Fiat E-Doblo".lower(),
                            "Fiat Ducato".lower(),
                            "Fiat Fiorino".lower(),
                            "Fiat Qubo".lower(),
                            "Fiat Scudo".lower(),
                            "Fiat Ulysse".lower(),
                            "Fiat Multipla".lower()]:
            return "Van"
        
        # Pickup
        elif lower_model in ["Fiat Fullback".lower(),
                            "Fiat Strada".lower(),
                            "Fiat Talento".lower()]:
            return "Pickup"
    elif lower_brand == "ford":
        # Sedan
        if lower_model in ["Ford Crown".lower(),
                        "Ford Escort".lower(),
                        "Ford Fusion".lower(),
                        "Ford Gran Torino".lower(),
                        "Ford Mondeo".lower(),
                        "Ford Taurus".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Ford B-Max".lower(),
                            "Ford C-Max".lower(),
                            "Ford Fiesta".lower(),
                            "Ford Focus".lower(),
                            "Ford Focus C-Max".lower(),
                            "Ford Focus CC".lower(),
                            "Ford Ka/Ka+".lower(),
                            "Ford Puma".lower()]:
            return "Hatchback"
        
        # Coupe / Sports Car
        elif lower_model in ["Ford GT".lower(),
                            "Ford Mustang".lower(),
                            "Ford Probe".lower()]:
            return "Coupe"
        
        # Cabrio / Convertible
        elif lower_model in ["Ford Mustang Mach-E".lower(),
                            "Ford Streetka".lower()]:
            return "Cabrio"
        
        # SUV / Crossover
        elif lower_model in ["Ford Bronco".lower(),
                            "Ford EcoSport".lower(),
                            "Ford Edge".lower(),
                            "Ford Explorer".lower(),
                            "Ford Kuga".lower(),
                            "Ford M".lower(),
                            "Ford Maverick".lower(),
                            "Ford HR-V".lower()]:
            return "SUV"
        
        # Pickup / Truck
        elif lower_model in ["Ford F 150".lower(),
                            "Ford F 250".lower(),
                            "Ford F 350".lower(),
                            "Ford Courier".lower(),
                            "Ford Ranger".lower(),
                            "Ford Ranger Raptor".lower()]:
            return "Pickup"
        
        # Van / Minivan / MPV
        elif lower_model in ["Ford E-Transit".lower(),
                            "Ford Flex".lower(),
                            "Ford Galaxy".lower(),
                            "Ford Grand C-Max".lower(),
                            "Ford Grand Tourneo".lower(),
                            "Ford S-Max".lower(),
                            "Ford Tourneo".lower(),
                            "Ford Tourneo Connect".lower(),
                            "Ford Tourneo Courier".lower(),
                            "Ford Tourneo Custom".lower(),
                            "Ford Transit".lower(),
                            "Ford Transit Bus".lower(),
                            "Ford Transit Connect".lower(),
                            "Ford Transit Courier".lower(),
                            "Ford Transit Custom".lower(),
                            "Ford Windstar".lower()]:
            return "Van"


    elif lower_brand == "honda":
        # Sedan
        if lower_model in ["Honda Accord".lower(),
                        "Honda Civic".lower(),
                        "Honda Insight".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Honda Jazz".lower(),
                            "Honda e".lower()]:
            return "Hatchback"
        
        # SUV / Crossover
        elif lower_model in ["Honda CR-V".lower(),
                            "Honda HR-V".lower()]:
            return "SUV"
        
        # Van / Minivan / MPV
        elif lower_model in ["Honda Odyssey".lower(),
                            "Honda Stream".lower()]:
            return "Van"
        
        # Coupe / Sports Car
        elif lower_model in ["Honda NSX".lower()]:
            return "Coupe"
    elif lower_brand == "hyundai":
        # Sedan
        if lower_model in ["Hyundai ACCENT".lower(),
                        "Hyundai ELANTRA".lower(),
                        "Hyundai SONATA".lower(),
                        "Hyundai GENESIS".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Hyundai Atos".lower(),
                            "Hyundai Getz".lower(),
                            "Hyundai i10".lower(),
                            "Hyundai i20".lower(),
                            "Hyundai i30".lower(),
                            "Hyundai i40".lower(),
                            "Hyundai VELOSTER".lower(),
                            "Hyundai MATRIX".lower()]:
            return "Hatchback"
        
        # Coupe / Sports Car
        elif lower_model in ["Hyundai Coupe".lower(),
                            "Hyundai Genesis Coupe".lower()]:
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Hyundai BAYON".lower(),
                            "Hyundai KONA".lower(),
                            "Hyundai KONA Elektro".lower(),
                            "Hyundai GRAND SANTA FE".lower(),
                            "Hyundai SANTA FE".lower(),
                            "Hyundai TUCSON".lower(),
                            "Hyundai IONIQ 5".lower(),
                            "Hyundai IONIQ 6".lower(),
                            "Hyundai IX20".lower(),
                            "Hyundai IX35".lower(),
                            "Hyundai IX55".lower(),
                            "Hyundai TERRACAN".lower()]:
            return "SUV"
        
        # Van / Minivan / MPV
        elif lower_model in ["Hyundai H 350".lower(),
                            "Hyundai H-1".lower(),
                            "Hyundai STARIA".lower(),
                            "Hyundai MATRIX".lower()]:
            return "Van"
        
        # Electric / Hybrid (if not mapped to hatchback or SUV)
        elif lower_model in ["Hyundai IONIQ".lower(),
                            "Hyundai NEXO".lower()]:
            return "Hatchback"


    elif lower_brand == "infiniti":
        # Sedan
        if lower_model in ["Infiniti G37".lower(),
                        "Infiniti M30".lower(),
                        "Infiniti M35".lower(),
                        "Infiniti M37".lower(),
                        "Infiniti Q50".lower(),
                        "Infiniti Q70".lower()]:
            return "Sedan"
        
        # Coupe / Sports Car
        elif lower_model in ["Infiniti Q60".lower()]:
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Infiniti EX30".lower(),
                            "Infiniti EX35".lower(),
                            "Infiniti EX37".lower(),
                            "Infiniti FX".lower(),
                            "Infiniti QX30".lower(),
                            "Infiniti QX50".lower(),
                            "Infiniti QX60".lower(),
                            "Infiniti QX70".lower(),
                            "Infiniti QX80".lower()]:
            return "SUV"


    elif lower_brand == "isuzu":
        # Pickup / Truck
        if lower_model in ["Isuzu D-Max".lower()]:
            return "Pickup"
        
        # SUV / Off-road
        elif lower_model in ["Isuzu Trooper".lower()]:
            return "SUV"
    elif lower_brand == "jaguar":
        # Sedan
        if lower_model in ["Jaguar X-Type".lower(),
                        "Jaguar XE".lower(),
                        "Jaguar XF".lower(),
                        "Jaguar XJ".lower()]:
            return "Sedan"
        
        # Coupe / Sports Car
        elif lower_model in ["Jaguar F-Type".lower(),
                            "Jaguar XK".lower(),
                            "Jaguar XKR".lower()]:
            return "Coupe"
        
        # SUV / Crossover
        elif lower_model in ["Jaguar E-Pace".lower(),
                            "Jaguar F-Pace".lower(),
                            "Jaguar I-Pace".lower()]:
            return "SUV"
    elif lower_brand == "jeep":
        # SUV / Off-road
        if lower_model in ["Jeep Avenger".lower(),
                        "Jeep Cherokee".lower(),
                        "Jeep Commander".lower(),
                        "Jeep Compass".lower(),
                        "Jeep Grand Cherokee".lower(),
                        "Jeep Patriot".lower(),
                        "Jeep Renegade".lower(),
                        "Jeep Wagoneer".lower(),
                        "Jeep Wrangler".lower()]:
            return "SUV"
        
        # Pickup
        elif lower_model in ["Jeep Gladiator".lower()]:
            return "Pickup"
        
    elif lower_brand == "kia":
        # Sedan
        if lower_model in ["Kia Cerato".lower(),
                        "Kia Optima".lower(),
                        "Kia Opirus".lower(),
                        "Kia Stinger".lower()]:
            return "Sedan"
        
        # Hatchback / Compact
        elif lower_model in ["Kia Ceed / cee'd".lower(),
                            "Kia Picanto".lower(),
                            "Kia ProCeed / pro_cee'd".lower(),
                            "Kia Rio".lower(),
                            "Kia Shuma".lower(),
                            "Kia Venga".lower(),
                            "Kia XCeed".lower()]:
            return "Hatchback"
        
        # Wagon / Estate / MPV
        elif lower_model in ["Kia Ceed SW / cee'd SW".lower(),
                            "Kia Carens".lower(),
                            "Kia Joice".lower()]:
            return "Wagon"
        
        # SUV / Crossover
        elif lower_model in ["Kia EV6".lower(),
                            "Kia Niro".lower(),
                            "Kia e-Niro".lower(),
                            "Kia Sorento".lower(),
                            "Kia Sportage".lower(),
                            "Kia Stonic".lower()]:
            return "SUV"
        
        # Van / Minivan
        elif lower_model in ["Kia Carnival".lower()]:
            return "Van"

    elif lower_brand == "lada":
        # Hatchback
        if lower_model in ["Lada 111".lower(),
                        "Lada Kalina".lower(),
                        "Lada Priora".lower(),
                        "Lada Vesta".lower()]:
            return "Hatchback"
        
        # SUV / Off-road
        elif lower_model in ["Lada 4x4".lower(),
                            "Lada Niva".lower(),
                            "Lada Taiga".lower(),
                            "Lada Urban".lower()]:
            return "SUV"
        
        # Sedan
        elif lower_model in ["Lada Granta".lower(),
                            "Lada Nova".lower()]:
            return "Sedan"


    elif lower_brand == "lamborghini":
        # Coupe / Supercar
        if lower_model in ["Lamborghini Aventador".lower(),
                        "Lamborghini Diablo".lower(),
                        "Lamborghini Gallardo".lower(),
                        "Lamborghini Huracan".lower(),
                        "Lamborghini Murciélago".lower()]:
            return "Coupe"
        
        # SUV
        elif lower_model in ["Lamborghini Urus".lower()]:
            return "SUV"


    elif lower_brand == "lancia":
        # Sedan
        if lower_model in ["Lancia Dedra".lower(),
                        "Lancia Kappa".lower(),
                        "Lancia Thema".lower(),
                        "Lancia Thesis".lower()]:
            return "Sedan"
        
        # Hatchback
        elif lower_model in ["Lancia Delta".lower(),
                            "Lancia Lybra".lower(),
                            "Lancia Y".lower(),
                            "Lancia Ypsilon".lower()]:
            return "Hatchback"
        
        # Convertible
        elif lower_model in ["Lancia Flavia".lower()]:
            return "Convertible"
        
        # MPV / Van
        elif lower_model in ["Lancia MUSA".lower(),
                            "Lancia Phedra".lower(),
                            "Lancia Voyager".lower(),
                            "Lancia ZETA".lower()]:
            return "Van"

    elif lower_brand == "land rover":
        # SUV / Off-road
        if lower_model in [
            "Land Rover Defender".lower(),
            "Land Rover Discovery".lower(),
            "Land Rover Discovery Sport".lower(),
            "Land Rover Freelander".lower(),
            "Land Rover Range Rover".lower(),
            "Land Rover Range Rover Evoque".lower(),
            "Land Rover Range Rover Sport".lower(),
            "Land Rover Range Rover Velar".lower()
        ]:
            return "SUV"


    elif lower_brand == "maserati":
        # Sedan
        if lower_model in [
            "Maserati Ghibli".lower(),
            "Maserati Quattroporte".lower()
        ]:
            return "Sedan"
        
        # Coupe / Sport
        elif lower_model in [
            "Maserati 3200".lower(),
            "Maserati 4200".lower(),
            "Maserati Coupe".lower(),
            "Maserati GranSport".lower(),
            "Maserati GranTurismo".lower(),
            "Maserati MC20".lower()
        ]:
            return "Coupe"
        
        # Convertible
        elif lower_model in [
            "Maserati GranCabrio".lower(),
            "Maserati Spyder".lower()
        ]:
            return "Convertible"
        
        # SUV
        elif lower_model in [
            "Maserati Grecale".lower(),
            "Maserati Levante".lower()
        ]:
            return "SUV"


    elif lower_brand == "mazda":
        # Hatchback
        if lower_model in [
            "Mazda 2".lower(),
            "Mazda 3".lower(),
            "Mazda 323".lower()
        ]:
            return "Hatchback"
        
        # Sedan
        elif lower_model in [
            "Mazda 6".lower()
        ]:
            return "Sedan"
        
        # MPV / Van
        elif lower_model in [
            "Mazda 5".lower()
        ]:
            return "Van"
        
        # Pickup
        elif lower_model in [
            "Mazda BT-50".lower()
        ]:
            return "Pickup"
        
        # SUV
        elif lower_model in [
            "Mazda CX-3".lower(),
            "Mazda CX-30".lower(),
            "Mazda CX-5".lower(),
            "Mazda CX-60".lower(),
            "Mazda CX-7".lower(),
            "Mazda CX-9".lower(),
            "Mazda MX-30".lower(),
            "Mazda Tribute".lower()
        ]:
            return "SUV"
        
        # Coupe / Roadster
        elif lower_model in [
            "Mazda MX-5".lower(),
            "Mazda RX-8".lower()
        ]:
            return "Coupe"


    elif lower_brand == "mercedes-benz":
        # Hatchback
        if lower_model in [
            "Mercedes-Benz A 140".lower(),
            "Mercedes-Benz A 150".lower(),
            "Mercedes-Benz A 160".lower(),
            "Mercedes-Benz A 170".lower(),
            "Mercedes-Benz A 180".lower(),
            "Mercedes-Benz A 190".lower(),
            "Mercedes-Benz A 200".lower(),
            "Mercedes-Benz A 210".lower(),
            "Mercedes-Benz A 220".lower(),
            "Mercedes-Benz A 250".lower(),
            "Mercedes-Benz A 35 AMG".lower(),
            "Mercedes-Benz A 45 AMG".lower(),
            "Mercedes-Benz B 150".lower(),
            "Mercedes-Benz B 160".lower(),
            "Mercedes-Benz B 170".lower(),
            "Mercedes-Benz B 180".lower(),
            "Mercedes-Benz B 200".lower(),
            "Mercedes-Benz B 220".lower(),
            "Mercedes-Benz B 250".lower(),
            "Mercedes-Benz B Electric Drive".lower(),
            "Mercedes-Benz CLC".lower()
        ]:
            return "Hatchback"

        # Sedan
        elif any(x in lower_model for x in ["c", "cla", "cls", "e", "eqe", "s", "maybach"]):
            return "Sedan"

        # Coupe / Cabrio
        elif any(x in lower_model for x in ["cl", "clk", "sl", "slc", "slk", "amg gt", "sls", "slr"]):
            return "Coupe"

        # SUV
        elif any(x in lower_model for x in ["gl", "gle", "gls", "gla", "glb", "glc", "glk", "g ", "eqb", "eqa", "eqc"]):
            return "SUV"

        # Van
        elif any(x in lower_model for x in ["v ", "viano", "vito", "citan", "sprinter", "marco polo", "vaneo", "vario", "t-class", "r "]):
            return "Van"

        # Pickup
        elif "X " in lower_model:
            return "Pickup"

    elif lower_brand == "mini":
        # Convertible
        if "cabrio" in lower_model or "roadster" in lower_model:
            return "Convertible"
        # SUV / Crossover
        elif "countryman" in lower_model:
            return "SUV"
        # Wagon / Estate
        elif "clubman" in lower_model:
            return "Wagon"
        # Coupe / Sport
        elif "coupe" in lower_model or "paceman" in lower_model:
            return "Coupe"
        # Hatchback (default Mini style)
        else:
            return "Hatchback"


    elif lower_brand == "mitsubishi":
        # SUV / Crossover
        if lower_model in [
            "mitsubishi asx".lower(),
            "mitsubishi eclipse cross".lower(),
            "mitsubishi outlander".lower(),
            "mitsubishi pajero".lower(),
        ]:
            return "SUV"
        # Pickup
        elif "l200" in lower_model:
            return "Pickup"
        # Hatchback
        elif lower_model in [
            "mitsubishi colt".lower(),
            "mitsubishi space star".lower()
        ]:
            return "Hatchback"
        # Sedan
        elif lower_model in [
            "mitsubishi carisma".lower(),
            "mitsubishi galant".lower(),
            "mitsubishi lancer".lower()
        ]:
            return "Sedan"
        # MPV / Van
        elif lower_model in [
            "mitsubishi grandis".lower(),
            "mitsubishi space gear".lower(),
            "mitsubishi space runner".lower()
        ]:
            return "Van"
        # Coupe
        elif lower_model in [
            "mitsubishi eclipse".lower()
        ]:
            return "Coupe"
        # Electric compact
        elif "i-miev" in lower_model:
            return "Hatchback"


    elif lower_brand == "nissan":
        # Coupe / Sport
        if lower_model in [
            "nissan 350z".lower(),
            "nissan 370z".lower(),
            "nissan gt-r".lower()
        ]:
            return "Coupe"
        # Sedan / Hatchback compact
        elif lower_model in [
            "nissan almera".lower(),
            "nissan primera".lower(),
            "nissan pulsar".lower(),
            "nissan tiida".lower(),
            "nissan micra".lower(),
            "nissan pixo".lower(),
            "nissan note".lower()
        ]:
            return "Hatchback"
        # SUV / Crossover
        elif lower_model in [
            "nissan juke".lower(),
            "nissan qashqai".lower(),
            "nissan qashqai+2".lower(),
            "nissan murano".lower(),
            "nissan pathfinder".lower(),
            "nissan patrol".lower(),
            "nissan terrano".lower(),
            "nissan x-trail".lower(),
            "nissan ariya".lower()
        ]:
            return "SUV"
        # Van / MPV
        elif any(x in lower_model for x in ["nv", "interstar", "primastar", "evalia", "serena", "cabstar", "townstar"]):
            return "Van"
        # Pickup
        elif any(x in lower_model for x in ["navara", "np300", "frontier", "pick up", "titan"]):
            return "Pickup"
        # Electric
        elif "leaf" in lower_model or "e-nv200" in lower_model or "townstar ev" in lower_model:
            return "Electric Hatchback"
        # Default fallback
        else:
            return "Hatchback"


    elif lower_brand == "opel":
        # Hatchback
        if lower_model in [
            "opel adam".lower(),
            "opel agila".lower(),
            "opel astra".lower(),
            "opel corsa".lower(),
            "opel corsa-e".lower(),
            "opel karl".lower(),
            "opel tigra".lower(),
            "opel omega".lower(),
            "opel vectra".lower(),
            "opel signum".lower(),
            "opel ampera".lower(),
            "opel ampera-e".lower(),
            "opel rocks-e".lower()
        ]:
            return "Hatchback"
        # Convertible
        elif "cascada" in lower_model:
            return "Convertible"
        # SUV / Crossover
        elif lower_model in [
            "opel antara".lower(),
            "opel crossland".lower(),
            "opel crossland x".lower(),
            "opel mokka".lower(),
            "opel mokka x".lower(),
            "opel mokka-e".lower(),
            "opel grandland".lower(),
            "opel grandland x".lower()
        ]:
            return "SUV"
        # Sedan
        elif lower_model in [
            "opel insignia".lower()
        ]:
            return "Sedan"
        # Coupe / Sport
        elif lower_model in [
            "opel gt".lower(),
            "opel speedster".lower()
        ]:
            return "Coupe"
        # Pickup
        elif lower_model in [
            "opel campo".lower()
        ]:
            return "Pickup"
        # Van / MPV
        elif any(x in lower_model for x in ["combo", "movano", "vivaro", "zafira"]):
            return "Van"

    elif lower_brand == "peugeot":
        # City car / Hatchback
        if lower_model in [
            "peugeot 1007", "peugeot 107", "peugeot 108", "peugeot 206",
            "peugeot 207", "peugeot 208", "peugeot 307", "peugeot 308",
            "peugeot 406", "peugeot 407", "peugeot 408", "peugeot 508",
            "peugeot e-208", "peugeot ion"
        ]:
            return "Hatchback"
        # SUV / Crossover
        elif lower_model in [
            "peugeot 2008", "peugeot 3008", "peugeot 4007", "peugeot 4008",
            "peugeot 5008", "peugeot e-2008"
        ]:
            return "SUV"
        # Coupe / Sport
        elif "rcz" in lower_model:
            return "Coupe"
        # MPV / Van
        elif any(x in lower_model for x in ["bipper", "boxer", "camper", "expert", "partner", "rifter", "traveller"]):
            return "Van"
        # Default fallback
        else:
            return "Hatchback"


    elif lower_brand == "porsche":
        # Coupe / Sport
        if any(x in lower_model for x in ["911", "718", "918", "991", "992", "993", "996", "997", "boxster", "cayman", "carrera gt", "targa", "spyder"]):
            return "Coupe"
        # Sedan
        elif "panamera" in lower_model:
            return "Sedan"
        # SUV
        elif any(x in lower_model for x in ["cayenne", "macan"]):
            return "SUV"
        # Electric sedan
        elif "taycan" in lower_model:
            return "Electric Sedan"
        # Default fallback
        else:
            return "Coupe"


    elif lower_brand == "proton":
        return "Sedan"


    elif lower_brand == "renault":
        # SUV / Crossover
        if lower_model in [
            "renault arkana", "renault austral", "renault captur", "renault kadjar",
            "renault koleos"
        ]:
            return "SUV"
        # Hatchback / Compact
        elif lower_model in [
            "renault clio", "renault megane", "renault megane e-tech",
            "renault twingo", "renault wind", "renault zoe", "renault twizy"
        ]:
            return "Hatchback"
        # Sedan
        elif lower_model in [
            "renault laguna", "renault latitude", "renault talisman"
        ]:
            return "Sedan"
        # MPV / Van
        elif any(x in lower_model for x in [
            "espace", "grand espace", "grand scenic", "kangoo", "express",
            "trafic", "master", "modus", "grand modus", "rapid"
        ]):
            return "Van"
        # Coupe / Sport
        elif "alpine" in lower_model:
            return "Coupe"
        # Pickup
        elif "alaskan" in lower_model:
            return "Pickup"
        # Default fallback
        else:
            return "Hatchback"


    elif lower_brand == "rover":
        # Sedan / Hatchback
        if any(x in lower_model for x in ["214", "25", "416", "45", "620", "75", "825"]):
            return "Sedan"
        # Compact
        elif "streetwise" in lower_model:
            return "Hatchback"
        # Classic Mini
        elif "mini" in lower_model:
            return "Hatchback"
        else:
            return "Sedan"


    elif lower_brand == "saab":
        # Sedan / Coupe
        if any(x in lower_model for x in ["9-3", "9-5", "900", "9000", "93"]):
            return "Sedan"
        # SUV
        elif any(x in lower_model for x in ["9-4x", "9-7x"]):
            return "SUV"
        else:
            return "Sedan"


    elif lower_brand == "seat":
        # Hatchback
        if lower_model in [
            "seat ibiza", "seat leon", "seat leon e-hybrid", "seat toledo", "seat mii"
        ]:
            return "Hatchback"
        # SUV / Crossover
        elif lower_model in [
            "seat arona", "seat ateca", "seat tarraco"
        ]:
            return "SUV"
        # MPV / Van
        elif lower_model in [
            "seat alhambra", "seat altea", "seat altea xl"
        ]:
            return "Van"
        # Sedan
        elif lower_model in [
            "seat cordoba", "seat exeo"
        ]:
            return "Sedan"
        else:
            return "Hatchback"

    elif lower_brand == "skoda":
        # Hatchback / Compact
        if lower_model in [
            "skoda 135", "skoda citigo", "skoda fabia", "skoda scala", "skoda rapid/spaceback"
        ]:
            return "Hatchback"
        # Sedan
        elif lower_model in [
            "skoda octavia", "skoda superb"
        ]:
            return "Sedan"
        # SUV / Crossover
        elif lower_model in [
            "skoda kamiq", "skoda karoq", "skoda kodiaq", "skoda yeti", "skoda enyaq"
        ]:
            return "SUV"
        # Van / MPV
        elif lower_model in [
            "skoda praktik", "skoda roomster"
        ]:
            return "Van"
        # Default fallback
        else:
            return "Hatchback"


    elif lower_brand == "smart":
        # City cars
        if any(x in lower_model for x in ["fortwo", "forfour", "city", "brabus"]):
            return "City Car"
        # Roadster / Coupe
        elif "roadster" in lower_model:
            return "Coupe"
        # SUV / Electric
        elif "smart #1" in lower_model:
            return "SUV"
        # Default fallback
        else:
            return "City Car"


    elif lower_brand == "ssangyong":
        # SUV / Crossover
        if lower_model in [
            "ssangyong actyon", "ssangyong korando", "ssangyong kyron",
            "ssangyong rexton", "ssangyong tivoli", "ssangyong xlv"
        ]:
            return "SUV"
        # Pickup
        elif "musso" in lower_model:
            return "Pickup"
        # MPV / Van
        elif "rodius" in lower_model:
            return "Van"
        # Default fallback
        else:
            return "SUV"


    elif lower_brand == "toyota":
        # Hatchback / Compact
        if lower_model in [
            "toyota auris", "toyota aygo", "toyota aygo x", "toyota corolla",
            "toyota yaris", "toyota yaris cross", "toyota iq", "toyota prius",
            "toyota prius+", "toyota verso-s"
        ]:
            return "Hatchback"
        # Sedan
        elif lower_model in [
            "toyota avensis", "toyota camry", "toyota mirai"
        ]:
            return "Sedan"
        # SUV / Crossover
        elif lower_model in [
            "toyota 4-runner", "toyota c-hr", "toyota corolla cross", "toyota highlander",
            "toyota land cruiser", "toyota rav 4", "toyota urban cruiser", "toyota bz4x"
        ]:
            return "SUV"
        # Pickup
        elif any(x in lower_model for x in ["hilux", "tacoma", "tundra"]):
            return "Pickup"
        # MPV / Van
        elif any(x in lower_model for x in ["avensis verso", "proace", "proace city", "previ", "sienna"]):
            return "Van"
        # Coupe / Sport
        elif any(x in lower_model for x in ["gr86", "gt86", "mr 2", "supra"]):
            return "Coupe"
        # Electric / Hydrogen
        elif "mirai" in lower_model:
            return "Electric Sedan"
        # Default fallback
        else:
            return "Hatchback"


    elif lower_brand == "volkswagen":
        # Hatchback
        if any(x in lower_model for x in [
            "golf", "polo", "lupo", "fox", "up!", "e-up!", "e-golf", "id.3"
        ]):
            return "Hatchback"
        # Sedan
        elif any(x in lower_model for x in [
            "bora", "vento", "arteon", "jetta", "passat", "phaeton"
        ]):
            return "Sedan"
        # SUV / Crossover
        elif any(x in lower_model for x in [
            "tiguan", "taigo", "t-roc", "t-cross", "touareg", "atlas", "id.4", "id.5"
        ]):
            return "SUV"
        # Van / MPV
        elif any(x in lower_model for x in [
            "caddy", "crafter", "caravelle", "multivan", "transporter", "sharan",
            "touran", "california", "bus", "grand california", "t5", "t6", "t6.1", "t7"
        ]):
            return "Van"
        # Coupe / Convertible
        elif any(x in lower_model for x in [
            "scirocco", "corrado", "eos", "golf cabriolet", "xl1"
        ]):
            return "Coupe"
        # Pickup
        elif "amarok" in lower_model:
            return "Pickup"
        # Classic
        elif any(x in lower_model for x in ["beetle", "new beetle", "käfer"]):
            return "Classic"
        # Electric Van
        elif "id. buzz" in lower_model:
            return "Electric Van"
        # Default fallback
        else:
            return "Hatchback"


    elif lower_brand == "volvo":
        # Sedan
        if any(x in lower_model for x in [
            "s40", "s60", "s80", "s90", "850", "940"
        ]):
            return "Sedan"
        # Wagon / Estate
        elif any(x in lower_model for x in [
            "v40", "v50", "v60", "v70", "v90"
        ]):
            return "Wagon"
        # Crossover / SUV
        elif any(x in lower_model for x in [
            "xc40", "xc60", "xc70", "xc90"
        ]):
            return "SUV"
        # Coupe / Convertible
        elif any(x in lower_model for x in ["c30", "c40", "c70"]):
            return "Coupe"
        # Default fallback
        else:
            return "Sedan"


    return None


def populate_cars_table(df: pd.DataFrame, db_config: dict, populate_type: bool = False, batch_size: int = 500) -> None:
    """Create table if needed and insert rows from DataFrame.

    `subtype` column will be taken from `fuel_type`.
    If `populate_type` is True, determine `type` (body type) using brand+model via
    `get_body_type`.
    """
    conn = psycopg2.connect(**db_config)
    cur = conn.cursor()

    insert_sql = (
        "INSERT INTO cars (brand, model, year, price, power_kw, power_ps, type, subtype, engine_size, transmission) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
    )

    batch = []
    total = 0

    for idx, row in df.iterrows():
        brand = row.get("brand") if "brand" in df.columns else None
        model = row.get("model") if "model" in df.columns else None
        year = int(row.get("year")) if ("year" in df.columns and not pd.isna(row.get("year"))) else None
        price = float(row.get("price_in_euro")) if ("price_in_euro" in df.columns and not pd.isna(row.get("price_in_euro"))) else None
        power_kw = float(row.get("power_kw")) if ("power_kw" in df.columns and not pd.isna(row.get("power_kw"))) else None
        power_ps = float(row.get("power_ps")) if ("power_ps" in df.columns and not pd.isna(row.get("power_ps"))) else None
        fuel_type = row.get("fuel_type") if "fuel_type" in df.columns else None
        transmission = row.get("transmission_type") if "transmission_type" in df.columns else None
        engine = row.get("offer_description") if "offer_description" in df.columns else None

        # enforce sizes
        brand_s = brand[:50] if isinstance(brand, str) else brand
        model_s = model[:100] if isinstance(model, str) else model
        engine_s = engine[:50] if isinstance(engine, str) else engine
        trans_s = transmission[:30] if isinstance(transmission, str) else transmission
        type_s = fuel_type[:50] if isinstance(fuel_type, str) else fuel_type

        # determine subtype (fuel) and type (body)
        subtype_db = type_s  # fuel_type maps to subtype in your desired schema
        type_db = None
        if populate_type and brand_s and model_s:
            try:
                type_db = get_body_type(brand_s, model_s)
            except Exception:
                type_db = None

        batch.append((brand_s, model_s, year, price, power_kw, power_ps, type_db, subtype_db, engine_s, trans_s))

        if len(batch) >= batch_size:
            cur.executemany(insert_sql, batch)
            conn.commit()
            total += len(batch)
            print(f"Inserted {total} rows...")
            batch = []

    if batch:
        cur.executemany(insert_sql, batch)
        conn.commit()
        total += len(batch)
        print(f"Inserted total {total} rows.")

    # always close connection
    cur.close()
    conn.close()


def main():
    """Simple main: always populate the DB from the CSV.

    This function intentionally removes the previous CLI surface and will
    simply locate the CSV, load it, and insert rows into the `cars` table.
    To enable body-type population, set `populate_type=True` below or edit
    this function if you want a different default.
    """
    data_path = resolve_data_path()
    df = load_and_clean_csv(data_path)

    print("Populating database from CSV (including body type detection)...")
    populate_cars_table(df, DB_CONFIG, populate_type=True)
    print("Done.")


if __name__ == "__main__":
    main()
