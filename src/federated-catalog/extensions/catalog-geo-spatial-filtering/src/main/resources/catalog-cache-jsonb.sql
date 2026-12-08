-- The catalog cache in jsonb, with each catalog's access policies kept beside it (see README).
-- Registered before the stock cache-schema.sql, so it creates the table itself; that one is then a no-op.
CREATE TABLE IF NOT EXISTS edc_federated_catalog
(
    id      VARCHAR PRIMARY KEY NOT NULL,
    catalog JSONB,
    marked  BOOLEAN DEFAULT FALSE
);

-- a cache created as json by an earlier version; stock EDC writes ?::json, which Postgres casts to jsonb on assignment
DO
$$
    BEGIN
        IF (SELECT data_type FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'edc_federated_catalog' AND column_name = 'catalog') = 'json' THEN
            ALTER TABLE edc_federated_catalog ALTER COLUMN catalog TYPE JSONB USING catalog::jsonb;
        END IF;
    END
$$;

-- every access policy of the catalog's datasets, computed by Postgres in the same write as the catalog
ALTER TABLE edc_federated_catalog
    ADD COLUMN IF NOT EXISTS access_policies JSONB GENERATED ALWAYS AS
        (jsonb_path_query_array(catalog, '$.datasets[*].properties."https://w3id.org/psnc/policy/v1/accessPolicies".*')) STORED;
