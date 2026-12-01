# .github

## 1. What does this directory do? / Thư mục này làm gì?

This directory configures GitHub Actions and contribution templates for the repository.

Thư mục này cấu hình GitHub Actions và template đóng góp cho repository.

## Manual UI deployment to AWS / Deploy UI thủ công lên AWS

Workflow [`deploy-ui-aws.yml`](workflows/deploy-ui-aws.yml) deploys the
recruiter web service and its PostgreSQL dependency. It is manual-only: open
**Actions → Deploy Recruiter UI to AWS → Run workflow**, enter the Git ref
(normally `main`), and start the workflow.

Pull Request CI runs the UI tests before a change is merged. The manual
deployment job runs directly on the self-hosted EC2 runner. It pulls the
selected ref (normally `main`), rebuilds the `web` Docker service, and checks
`http://127.0.0.1:8001/` on the server. It does not deploy the anonymizer API
or the AWS viewer.

The web image includes FastEmbed and the public MiniLM model. AWS requires a
successful semantic inference check before the application can accept HTTP
requests, so the existing HTTP check also waits for that startup gate. A failed
model load makes deployment fail rather than silently running four-tier scoring.
See [semantic deployment settings](../deploy/README.md#so-khớp-ngữ-nghĩa-trên-aws).

Required repository/environment secrets are:

- `DEPLOY_PATH` — server checkout, normally `/home/ec2-user/cv-anonymizer`.

Store `DEPLOY_PATH` under the `production` environment. The self-hosted runner
removes the need to store an SSH private key in GitHub Actions. Never commit a
key, `.env`, AWS credentials, or runtime data.

The EC2 host should proxy `cvanonymizer.daole.me` through Nginx to the existing local
web port `127.0.0.1:8001`. Keep port 8001 closed in the Security Group; expose
only ports 80/443 and restricted SSH.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [workflows/](workflows/) — CI workflow definitions / định nghĩa CI.
- [ISSUE_TEMPLATE/](ISSUE_TEMPLATE/) — issue forms/templates / template issue.
- [pull_request_template.md](pull_request_template.md) — pull request template / template PR.

## 3. How do I use it? / Sử dụng như thế nào?

Contributors use the issue and PR templates when opening GitHub work; CI runs automatically after a push or pull request.

Contributor dùng template issue và PR khi tạo công việc trên GitHub; CI tự chạy sau push hoặc pull request.
