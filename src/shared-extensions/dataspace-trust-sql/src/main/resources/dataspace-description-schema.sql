CREATE TABLE IF NOT EXISTS psnc_dataspace_description
(
    single_row  BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (single_row),
    description JSON NOT NULL
);

CREATE TABLE IF NOT EXISTS psnc_trusted_issuer_list
(
    single_row  BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (single_row),
    issuer_list JSON NOT NULL
);

-- times in epoch milliseconds
CREATE TABLE IF NOT EXISTS psnc_verified_credential
(
    verifier      VARCHAR NOT NULL,
    holder        VARCHAR NOT NULL,
    credential_id VARCHAR NOT NULL,
    credential    JSON    NOT NULL,
    expires_at    BIGINT,
    checked_at    BIGINT  NOT NULL,
    PRIMARY KEY (verifier, holder, credential_id)
);
