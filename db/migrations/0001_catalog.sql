-- Primeiro recorte local: cadastros e identidade. Sem dados de demonstração.
CREATE SCHEMA erp;
REVOKE ALL ON SCHEMA erp FROM PUBLIC;

CREATE TABLE erp.users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    google_subject text NOT NULL UNIQUE CHECK (btrim(google_subject) <> ''),
    email text NOT NULL CHECK (btrim(email) <> ''),
    name text NOT NULL CHECK (btrim(name) <> ''),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_unique ON erp.users (lower(email));

CREATE TABLE erp.customers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> ''),
    email text,
    phone text,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES erp.users(id)
);
CREATE TABLE erp.suppliers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> ''),
    email text,
    phone text,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES erp.users(id)
);
CREATE TABLE erp.categories (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> ''),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES erp.users(id)
);
CREATE UNIQUE INDEX categories_name_unique ON erp.categories (lower(name));
CREATE TABLE erp.stock_locations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> ''),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES erp.users(id)
);
CREATE UNIQUE INDEX stock_locations_name_unique ON erp.stock_locations (lower(name));
CREATE TABLE erp.products (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku text NOT NULL CHECK (btrim(sku) <> ''),
    name text NOT NULL CHECK (btrim(name) <> ''),
    category_id bigint NOT NULL REFERENCES erp.categories(id),
    sale_price numeric(14,2) NOT NULL CHECK (sale_price >= 0),
    minimum_stock integer NOT NULL DEFAULT 0 CHECK (minimum_stock >= 0),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by bigint NOT NULL REFERENCES erp.users(id)
);
CREATE UNIQUE INDEX products_sku_unique ON erp.products (lower(sku));
CREATE INDEX products_category_idx ON erp.products(category_id);

CREATE FUNCTION erp.set_updated_at() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION erp.set_updated_at() FROM PUBLIC;

CREATE TRIGGER customers_updated BEFORE UPDATE ON erp.customers
FOR EACH ROW EXECUTE FUNCTION erp.set_updated_at();
CREATE TRIGGER suppliers_updated BEFORE UPDATE ON erp.suppliers
FOR EACH ROW EXECUTE FUNCTION erp.set_updated_at();
CREATE TRIGGER categories_updated BEFORE UPDATE ON erp.categories
FOR EACH ROW EXECUTE FUNCTION erp.set_updated_at();
CREATE TRIGGER locations_updated BEFORE UPDATE ON erp.stock_locations
FOR EACH ROW EXECUTE FUNCTION erp.set_updated_at();
CREATE TRIGGER products_updated BEFORE UPDATE ON erp.products
FOR EACH ROW EXECUTE FUNCTION erp.set_updated_at();
