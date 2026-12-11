# Deploying Agentic RAG for $0

One free VM runs everything: Caddy (HTTPS), the web app, the API, a background worker, Postgres with pgvector,
a llama.cpp model server and nightly backups. Monitoring uses free tiers of UptimeRobot and Sentry.
Nothing here needs a paid plan. Where a provider asks for a card, it is for identity verification only; never
upgrade the account.

## Accounts to create (you, not a script)

| Account | Why | Free tier (checked Dec 2026; confirm on the provider's page) |
|---|---|---|
| Oracle Cloud ("Always Free") | The VM | Ampere A1 ARM: reported as **2 OCPU / 12 GB** since June 2026 (was 4 / 24). 200 GB block storage. Sign-up asks for a card to verify identity. Stay on the Free Tier; do not upgrade to Pay As You Go. |
| DuckDNS (sign in with GitHub) | A free hostname, e.g. `myrag.duckdns.org` | Free, up to 5 subdomains |
| UptimeRobot | Alerts when `/api/health` fails | 50 monitors, 5-minute checks. Read the terms: one report says the free plan is for non-commercial use. |
| Sentry | Error reports from the API | Developer plan: 1 user, about 5,000 errors/month |
| Kaggle (phone-verified) | GPU for the vLLM benchmark (`bench/`) | About 30 GPU hours/week, 2× T4, 12-hour sessions |

If Oracle refuses the sign-up or has no A1 capacity in your region, the free fallback is: app on Render or Koyeb free,
database on Supabase free (has pgvector), and no self-hosted model in production (the eval and vLLM benchmark still run).
That fallback can't host the model: free app platforms give 0.5 GB of RAM.

## 1. Create the VM (Oracle console)

1. Compute → Instances → Create instance. Image: **Ubuntu 24.04 (aarch64)**. Shape: **VM.Standard.A1.Flex**, 2 OCPU, 12 GB.
   Check the Always Free badge is shown before you click Create.
2. Add your SSH public key (`cat ~/.ssh/id_ed25519.pub`). Boot volume: 100 GB is plenty.
3. Networking → the instance's subnet → Security list → add ingress rules for TCP **80** and **443** from `0.0.0.0/0`.
4. Note the public IP.

## 2. Point a hostname at it (DuckDNS)

At duckdns.org create a subdomain and set its IP to the VM's public IP. The hostname is `DOMAIN` below.

## 3. Prepare the VM

```bash
ssh ubuntu@<public-ip>
# Ubuntu's image also blocks ports in iptables; open 80 and 443:
sudo iptables -I INPUT 6 -p tcp --dport 80 -j ACCEPT && sudo iptables -I INPUT 6 -p tcp --dport 443 -j ACCEPT
sudo apt-get update && sudo apt-get install -y iptables-persistent docker.io docker-compose-v2 git
sudo netfilter-persistent save
sudo usermod -aG docker ubuntu && exit   # log in again so the group applies
```

## 4. Configure and start

```bash
ssh ubuntu@<public-ip>
git clone https://github.com/Eyuelwoldeh/agentic-rag-system.git && cd agentic-rag-system
cat > .env.prod <<EOF
DOMAIN=myrag.duckdns.org
ACME_EMAIL=you@example.com
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRETS_KEY=$(python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
SENTRY_DSN=
EOF
chmod 600 .env.prod
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker compose -f docker-compose.prod.yml logs -f llm   # first start downloads the model (~2 GB)
```

Back up `.env.prod` somewhere safe: without `SECRETS_KEY` the stored connector tokens and API keys can't be decrypted.

Open `https://DOMAIN`, create the admin account (the first person to sign up becomes admin; do it right away),
then invite people in **Settings → Team**. There is no public sign-up.

Check it:

```bash
curl -s https://DOMAIN/api/health   # {"ok": true, "db": true, "model": {"ok": true, ...}, "worker": {...}}
```

## 5. Monitoring

- **UptimeRobot:** New monitor → HTTP(s) → `https://DOMAIN/api/health`, every 5 minutes. It returns 503 when the
  database or the model server is down, so either one alerts.
- **Sentry:** create a Python/FastAPI project, copy its DSN into `SENTRY_DSN` in `.env.prod`, then
  `docker compose -f docker-compose.prod.yml --env-file .env.prod up -d api worker`. Request bodies, cookies and query
  strings are stripped before anything is sent.
- **Logs:** the API and worker log one JSON line per request (method, route, status, ms; never content):
  `docker compose -f docker-compose.prod.yml logs -f api`.
- **Service metrics:** in the app, Administration → Service metrics (questions per day, people per week, latency
  p50/p95, model tokens/s, error rate, helpful rate).

## Backups

The `backup` service writes `backups/rag-YYYY-MM-DD.dump` at 03:00 UTC and keeps 14 days. Restore:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
  pg_restore -U rag -d rag --clean --if-exists < backups/rag-2026-12-20.dump
```

Copies on the same disk don't survive losing the VM; download one now and then (`scp ubuntu@<ip>:agentic-rag-system/backups/*.dump .`).

## Updating

```bash
git pull && docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

## Changing the model

Set `LLM_MODEL_REPO` (any GGUF on Hugging Face, `repo:quant`) and `LLM_MODEL_NAME` in `.env.prod`, then
`up -d llm api worker`. Run the evals against it first (README, "Test and evaluate"). On 2 OCPU, 1.5B–3B models at Q4
are the practical range.
