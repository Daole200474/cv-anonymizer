# Vault deployment

> [!NOTE]
> Configuration files for Vault Agent sidecars are located at [`deploy/vault/`](../../deploy/vault/README.md).
> Recruiter production uses [`deploy/compose/docker-compose.vault.yml`](../../deploy/compose/docker-compose.vault.yml). The separate company anonymizer stack uses [`deploy/compose/docker-compose.anonymizer.vault.yml`](../../deploy/compose/docker-compose.anonymizer.vault.yml).

## Scope

This project uses HashiCorp Vault to keep deployment secrets out of Git, `.env`, and the Docker Compose definition. Vault is not a CV, PDF, mapping-file, or runtime-data store.

The current server design is a single-node Vault instance with TLS, Raft integrated storage, Shamir unseal keys, and a persistent audit volume. It is appropriate for the project VM but is not highly available: after a VM or Vault restart, an operator must unseal it with the configured key threshold.

## Compose modes

The Recruiter stack has no RustFS dependency: it uses PostgreSQL plus S3 in
production, or PostgreSQL plus filesystem storage locally. The company
anonymizer stack is separate and uses RustFS only on the company server.

```bash
# Recruiter UI on a developer machine.
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.local.yml up -d

# Server; Vault Agents provide all service credentials.
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml up -d

# Company anonymizer only; local development.
docker compose -f deploy/compose/docker-compose.anonymizer.yml -f deploy/compose/docker-compose.anonymizer.local.yml up -d

# Company anonymizer only; production with Vault.
sudo docker compose -f deploy/compose/docker-compose.anonymizer.yml -f deploy/compose/docker-compose.anonymizer.vault.yml up -d
```

Neither production Vault override reads `.env` for the credentials it manages.

## Web sidecar

`deploy/compose/docker-compose.vault.yml` is an opt-in production override for the recruiter web service. It starts one Vault Agent dedicated to `web`:

```text
Vault Agent (AppRole: cv-anonymizer-web)
  -> reads kv/cv-anonymizer/web only
  -> renders /vault/secrets/web.json
  -> web loads the JSON before Uvicorn starts
```

The agent and app share only the rendered-secrets volume. AppRole bootstrap credentials live in a distinct external Docker volume. Neither volume is source controlled.

## Storage and API sidecars (company anonymizer only)

The CV-anonymization path uses two more dedicated agents:

```text
storage-vault-agent (AppRole: cv-anonymizer-storage)
  -> reads kv/cv-anonymizer/storage only
  -> renders RustFS access_key and secret_key files in a volume mounted only by RustFS and this Agent
  -> RustFS reads them through RUSTFS_*_KEY_FILE

api-vault-agent (AppRole: cv-anonymizer-api)
  -> reads kv/cv-anonymizer/api only
  -> renders api.json
  -> anonymize API loads the JSON before Uvicorn starts
```

These services belong to `docker-compose.anonymizer.yml` and its matching
Vault override. They are never started by Recruiter UI commands and never
replace the Recruiter UI's private S3 bucket.

## Server prerequisites

Before applying the override, an operator must have:

- an active and unsealed Vault at `https://vault:8200` on the Docker network;
- the Vault CA certificate at `/opt/vault/bootstrap/ca.crt`;
- the `kv/cv-anonymizer/web` KV v2 secret, containing `RECRUITER_USERNAME` and `RECRUITER_PASSWORD`;
- the `cv-anonymizer-web` AppRole with read access only to that path.

If the company anonymizer stack is deployed too, it additionally needs the
`kv/cv-anonymizer/storage` and `kv/cv-anonymizer/api` KV v2 secrets plus the
matching least-privilege AppRoles.

Do not put any of these secret values in this repository, in `.env.example`, or in a Compose file.

### Optional AWS push configuration

The internal `storage.html` page can push **only anonymized PDFs** to the
separate AWS viewer host. When that feature is used, add these four values to
`kv/cv-anonymizer/api` as well: `PUSH_AWS_HOST`, `PUSH_AWS_USER`,
`PUSH_AWS_DIR`, and `PUSH_KEY_PATH`. The API Agent renders them only into its
private `api.json`; they must not be injected from the server `.env` file.

`PUSH_KEY_PATH` is the path inside the API container (currently
`/run/secrets/company-push-key`), not the private-key content. Keep the
private key and `known_hosts` as read-only server mounts, out of Git and out of
Vault. The AWS host must trust that key, and host-key checking remains strict.

On the company server, create the two files under a root-owned directory and
set their **absolute host paths** only in the ignored deployment `.env` file:

```dotenv
PUSH_SSH_KEY_FILE=/opt/cv-anonymizer/secrets/company-push-key
PUSH_SSH_KNOWN_HOSTS_FILE=/opt/cv-anonymizer/secrets/company-known_hosts
```

`deploy/compose/docker-compose.anonymizer.vault.yml` mounts these files read-only at
`/run/secrets/company-push-key` and `/run/secrets/company-known_hosts`. The
API explicitly uses that `known_hosts` file with strict host-key checking. Do
not copy either file into the repository, a Docker image, or Vault.

## One-time AppRole bootstrap

Each agent gets distinct bootstrap and rendered-secret volumes:

| Service | Bootstrap volume | Rendered-secret volume |
| --- | --- | --- |
| `web` | `cv-anonymizer-web-vault-bootstrap` | `cv-anonymizer-web-vault-secrets` |
| `storage` | `cv-anonymizer-storage-vault-bootstrap` | `cv-anonymizer-storage-vault-secrets` |
| `api` | `cv-anonymizer-api-vault-bootstrap` | `cv-anonymizer-api-vault-secrets` |

Create and initialize each pair with the same permissions as the web example below. Generate each Role ID and Secret ID from its matching AppRole; never reuse the web AppRole credential for storage or API.

Create the two Docker volumes on the server and make them writable by the Vault image user (`uid=100`, `gid=1000`):

```bash
sudo docker volume create cv-anonymizer-web-vault-bootstrap
sudo docker volume create cv-anonymizer-web-vault-secrets

sudo docker run --rm --user 0:0 --entrypoint /bin/sh \
  -v cv-anonymizer-web-vault-bootstrap:/vault/bootstrap \
  -v cv-anonymizer-web-vault-secrets:/vault/secrets \
  hashicorp/vault@sha256:962a92876e168d68eaaa24b0b8b49bbce1cb63024060a67bba95cd158a366fc2 \
  -ec 'chown -R 100:1000 /vault/bootstrap /vault/secrets && chmod 500 /vault/bootstrap && chmod 700 /vault/secrets'
```

The `storage` rendered-secrets volume is the one exception: RustFS runs as a
different user from the Vault Agent, so it must be able to traverse the
directory. When initializing the storage pair, use the same command with the
storage volume names, but set its rendered-secrets directory to `0755`:

```bash
sudo docker run --rm --user 0:0 --entrypoint /bin/sh \
  -v cv-anonymizer-storage-vault-bootstrap:/vault/bootstrap \
  -v cv-anonymizer-storage-vault-secrets:/vault/secrets \
  hashicorp/vault@sha256:962a92876e168d68eaaa24b0b8b49bbce1cb63024060a67bba95cd158a366fc2 \
  -ec 'chown -R 100:1000 /vault/bootstrap /vault/secrets && chmod 500 /vault/bootstrap && chmod 755 /vault/secrets'
```

`storage-agent.hcl` renders the two credential files with mode `0444`; do not
make the bootstrap credentials readable by RustFS.

Use a short-lived `dao-admin` session to write the AppRole credentials into the bootstrap volume. Redirecting the commands prevents the Role ID and Secret ID from appearing in the terminal:

```bash
sudo docker run --rm -it --user 0:0 --entrypoint /bin/sh \
  --network cv-anonymizer_default \
  -v /opt/vault/bootstrap/ca.crt:/vault/tls/ca.crt:ro \
  -v cv-anonymizer-web-vault-bootstrap:/vault/bootstrap \
  hashicorp/vault@sha256:962a92876e168d68eaaa24b0b8b49bbce1cb63024060a67bba95cd158a366fc2
```

Inside that temporary container, authenticate as `dao-admin`, then run:

```sh
vault read -field=role_id auth/approle/role/cv-anonymizer-web/role-id > /vault/bootstrap/role_id
vault write -f -field=secret_id auth/approle/role/cv-anonymizer-web/secret-id > /vault/bootstrap/secret_id
chown 100:1000 /vault/bootstrap/role_id /vault/bootstrap/secret_id
chmod 400 /vault/bootstrap/role_id /vault/bootstrap/secret_id
```

Do not print, commit, or send the Secret ID. It has a 30-day TTL in the current Vault role configuration. Rotate it before expiry by repeating the generation command and restarting `web-vault-agent`.

## Deploy and verify

From the repository root on the server:

```bash
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml config -q
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml up -d \
  web-vault-agent postgres web
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml logs --tail=100 \
  web-vault-agent postgres web

# Only on the company server when its anonymizer stack is needed:
sudo docker compose -f deploy/compose/docker-compose.anonymizer.yml -f deploy/compose/docker-compose.anonymizer.vault.yml up -d \
  storage-vault-agent api-vault-agent storage api
```

Open the recruiter login page and authenticate with the credentials stored in Vault. If the separate anonymizer stack is deployed, run it only with synthetic fixtures first, then verify anonymized output and storage behavior. Only after these checks succeed may an operator remove the corresponding credentials from the server-only `.env` file.

## Operations

- After Vault restarts, unseal it with the required number of Shamir key shares before dependent agents can start.
- Do not use the revoked initial root token. Use `dao-admin` for normal operator work.
- Keep the audit volume, Raft snapshot backups, TLS CA key, unseal shares, and AppRole Secret IDs out of Git.
- For a production high-availability deployment, use a separate Vault cluster rather than this single project VM.
