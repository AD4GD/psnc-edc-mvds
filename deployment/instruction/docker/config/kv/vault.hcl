ui = true
disable_mlock = true

listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = 1

  # Redaction applies to unauthenticated callers only (sys/health, sys/leader, sys/seal-status).
  redact_addresses    = true
  redact_cluster_name = true
  redact_version      = true
}

storage "file" {
  path = "/vault/file"
}
