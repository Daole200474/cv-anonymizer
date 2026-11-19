# No secret values belong in this file. The AppRole files are mounted at
# /vault/bootstrap and the rendered JSON is written to a separate shared volume.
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
{{- with secret "kv/data/cv-anonymizer/web" -}}
{
  "RECRUITER_USERNAME": {{ .Data.data.RECRUITER_USERNAME | toJSON }},
  "RECRUITER_PASSWORD": {{ .Data.data.RECRUITER_PASSWORD | toJSON }},
  "PGPASSWORD": {{ .Data.data.POSTGRES_PASSWORD | toJSON }},
  "LLM_API_KEYS": {{ .Data.data.LLM_API_KEYS | toJSON }}
}
{{- end -}}
EOT

  destination            = "/vault/secrets/web.json"
  perms                  = "0400"
  error_on_missing_key   = true
}

template {
  contents = <<EOT
{{- with secret "kv/data/cv-anonymizer/web" -}}
{{ .Data.data.POSTGRES_PASSWORD }}
{{- end -}}
EOT

  destination          = "/vault/secrets/postgres_password"
  perms                = "0400"
  error_on_missing_key = true
}
