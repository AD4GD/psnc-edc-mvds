CREATE TABLE IF NOT EXISTS psnc_dataspace_description
(
    single_row  BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (single_row),
    description JSON NOT NULL
);
