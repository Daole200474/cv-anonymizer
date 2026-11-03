# Renders exactly the S3-compatible settings needed by the anonymize API.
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
{{- with secret "kv/data/cv-anonymizer/api" -}}
{
  "MINIO_ROOT_USER": {{ .Data.data.MINIO_ROOT_USER | toJSON }},
  "MINIO_ROOT_PASSWORD": {{ .Data.data.MINIO_ROOT_PASSWORD | toJSON }},
  "MINIO_RAW_BUCKET": {{ .Data.data.MINIO_RAW_BUCKET | toJSON }},
  "MINIO_ANONYMIZED_BUCKET": {{ .Data.data.MINIO_ANONYMIZED_BUCKET | toJSON }},
  "PUSH_AWS_HOST": {{ .Data.data.PUSH_AWS_HOST | toJSON }},
  "PUSH_AWS_USER": {{ .Data.data.PUSH_AWS_USER | toJSON }},
  "PUSH_AWS_DIR": {{ .Data.data.PUSH_AWS_DIR | toJSON }},
  "PUSH_KEY_PATH": {{ .Data.data.PUSH_KEY_PATH | toJSON }}
}
{{- end -}}
EOT

  destination          = "/vault/secrets/api.json"
  perms                = "0400"
  error_on_missing_key = true
}
