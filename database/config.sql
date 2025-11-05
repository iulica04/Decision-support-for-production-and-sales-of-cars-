-- first step : create the database in pgAdmin
-- step 2: create the cars table

CREATE TABLE cars (
    id SERIAL PRIMARY KEY,
    brand VARCHAR(50),
    model VARCHAR(100),
    year INT,
    price NUMERIC(10,2),
    type VARCHAR(50),
    subtype VARCHAR(50),
    engine_size VARCHAR(50),
    transmission VARCHAR(30)
);

CREATE TABLE IF NOT EXISTS city (
    id SERIAL PRIMARY KEY,
    city VARCHAR(150),
    country VARCHAR(150),
    lat DOUBLE PRECISION,
    long DOUBLE PRECISION,
    iso2 VARCHAR(2),
    iso3 VARCHAR(3)
);

ALTER TABLE cars
ADD COLUMN power_kw INT,
ADD COLUMN power_ps INT;

ALTER TABLE people
ADD COLUMN id_city INT;

-- 2. Creează constrângerea de foreign key (presupunând că există tabela cities)
ALTER TABLE people
ADD CONSTRAINT fk_city
FOREIGN KEY (id_city)
REFERENCES cities(id)
ON DELETE SET NULL;


-----
INSERT INTO masini (brand, model, year, price, type, subtype, engine_size, transmission)
VALUES
  ('BYD', 'Atto 3', 2023, 35000.00, 'Electric', 'SUV', '60.5 kWh', 'Automatic'),
  ('BYD', 'Yuan Plus', 2023, 28000.00, 'Electric', 'SUV', '50 kWh', 'Automatic'),
  ('BYD', 'Seal', 2024, 45000.00, 'Electric', 'Sedan', '85 kWh', 'Automatic'),
  ('BYD', 'Tang', 2022, 42000.00, 'Electric', 'SUV', 'N/A', 'Automatic'),
  ('BYD', 'Han', 2023, 43000.00, 'Electric', 'Sedan', '85.4 kWh', 'Automatic'),
  ('BYD', 'Song Plus', 2023, 33000.00, 'Electric', 'SUV', '55 kWh', 'Automatic'),
  ('BYD', 'Song Pro', 2022, 31000.00, 'Plug-in Hybrid', 'SUV', '1.5 L + Electric', 'Automatic'),
  ('BYD', 'Sealion 07', 2024, 47000.00, 'Electric', 'SUV', 'N/A', 'Automatic'),
  ('BYD', 'Seagull', 2023, 22000.00, 'Electric', 'Hatchback', '30 kWh', 'Automatic'),
  ('BYD', 'Dolphin', 2023, 25000.00, 'Electric', 'Hatchback', '44.9 kWh', 'Automatic'),
  ('BYD', 'e6', 2021, 38000.00, 'Electric', 'MPV', '71.7 kWh', 'Automatic'),
  ('BYD', 'e2', 2022, 18000.00, 'Electric', 'Hatchback', '35 kWh', 'Automatic'),
  ('BYD', 'Qin Plus', 2022, 30000.00, 'Plug-in Hybrid', 'Sedan', '1.5 L + Electric', 'Automatic'),
  ('BYD', 'Song L', 2023, 32000.00, 'Electric', 'SUV', '50 kWh', 'Automatic'),
  ('BYD', 'Sealion 07', 2024, 47000.00, 'Electric', 'SUV', 'N/A', 'Automatic'),
  ('BYD', 'Xia', 2023, 20000.00, 'Electric', 'Hatchback', '33 kWh', 'Automatic'),
  ('BYD', 'Yuan UP', 2023, 23000.00, 'Electric', 'Hatchback', '40 kWh', 'Automatic'),
  ('BYD', 'Song Max', 2022, 29000.00, 'Plug-in Hybrid', 'MPV', '1.5 L + Electric', 'Automatic'),
  ('BYD', 'Fangchengbao Bao 8', 2023, 34000.00, 'Electric', 'SUV', '55 kWh', 'Automatic'),
  ('BYD', 'e7', 2023, 46000.00, 'Electric', 'Sedan', '85 kWh', 'Automatic');
