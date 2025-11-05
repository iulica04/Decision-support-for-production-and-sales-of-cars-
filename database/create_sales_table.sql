-- Create `sales` table linking people and cars
-- Run this in pgAdmin or psql against the target database.

CREATE TABLE IF NOT EXISTS sales (
    id SERIAL PRIMARY KEY,
    person_id INTEGER REFERENCES people(id) ON DELETE SET NULL,
    car_id INTEGER REFERENCES cars(id) ON DELETE SET NULL,
    sale_date DATE,
    sale_price NUMERIC(10,2)
);

-- Optional indexes
CREATE INDEX IF NOT EXISTS idx_sales_person ON sales(person_id);
CREATE INDEX IF NOT EXISTS idx_sales_car ON sales(car_id);
