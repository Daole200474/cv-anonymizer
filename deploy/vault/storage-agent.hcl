# Renders the two RustFS credential files consumed through the image's
# RUSTFS_*_FILE settings. No credential value is committed here.
exit_after_auth = false
pid_file = "/tmp/vault-agent.pid"

vault {
  address = "https://vault:8200"
  ca_cert = "/vault/tls/ca.crt"
}

auto_auth {
  method "approle" {
    mount_path = "auth/approle"

    config = {
      role_id_file_path                   = "/vault/bootstrap/role_id"
      secret_id_file_path                 = "/vault/bootstrap/secret_id"
      remove_secret_id_file_after_reading = false
    }
  }
}

template {
  contents = <<EOT
{{- with secret "kv/data/cv-anonymizer/storage" -}}
{{ .Data.data.MINIO_ROOT_USER }}
{{- end -}}
EOT

  destination          = "/vault/secrets/access_key"
  perms                = "0400"
  error_on_missing_key = true
}

template {
  contents = <<EOT
{{- with secret "kv/data/cv-anonymizer/storage" -}}
{{ .Data.data.MINIO_ROOT_PASSWORD }}
{{- end -}}
EOT

  destination          = "/vault/secrets/secret_key"
  perms                = "0400"
  error_on_missing_key = true
}
