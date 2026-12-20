# Deploy the backend on AWS (one EC2 server, Docker Compose)

Result: `https://<your-name>.duckdns.org/api/v1/health` returns `{"status":"ok","db":"ok"}`.

```
Phone app --HTTPS--> Caddy (80/443) --> FastAPI --> Postgres      (all on one EC2 instance)
```

Costs money only if you leave free-tier limits. Read **Part 0** first.

> The Docker image and `docker-compose.prod.yml` were validated (compose config, dependency install, app imports) but not built on a Docker host before this guide was written. If a step fails, see **Troubleshooting** at the end.

---

## Part 0 - Stay free

1. In the AWS console open **Billing -> Free Tier** and note which applies to you:
   - *Older account (12-month free tier):* 750 h/month of a `t2.micro`/`t3.micro`, 30 GB disk, 100 GB outbound data.
   - *New account (Free plan):* about $100+ of credits for ~6 months. Stay inside them.
2. **Billing -> Budgets -> Create budget:** a $1 monthly cost budget with email alerts at 50% and 100%. Turn on free-tier usage alerts under Billing preferences.
3. **Secure the root user with MFA.** Do the rest as an IAM user if you have one.
4. Use **one region** (e.g. `ap-southeast-1`) for everything, so nothing hides elsewhere.

Things that are *not* free: load balancers, NAT gateways, RDS beyond the free tier, App Runner, Fargate, extra disks, snapshots, and an Elastic IP that is not attached to a running instance.

---

## Part 1 - A hostname for HTTPS

Release builds of the app need HTTPS, and HTTPS needs a hostname. Free option: **DuckDNS**.

1. Sign in at https://www.duckdns.org and create a subdomain, e.g. `lostfound-yourname` -> `lostfound-yourname.duckdns.org`.
2. Leave the IP blank for now; you set it in Part 2.

(If you own a domain, create an `A` record to the server's IP instead.)

---

## Part 2 - Launch the EC2 server

**EC2 -> Launch instance**

| Setting | Value |
| --- | --- |
| Name | `lostfound-api` |
| AMI | Ubuntu Server 24.04 LTS |
| Instance type | `t3.micro` (or `t2.micro` if that is the free-tier-eligible one shown) |
| Key pair | Create new (RSA or ED25519), download the `.pem`, keep it safe |
| Storage | 20 GB gp3 (stay at or below 30 GB) |
| Security group | Create new with the 3 rules below |

Security group inbound rules:

| Type | Port | Source |
| --- | --- | --- |
| SSH | 22 | **My IP** (never 0.0.0.0/0) |
| HTTP | 80 | Anywhere (needed for the certificate) |
| HTTPS | 443 | Anywhere |

Do **not** open 5432 or 8000. Postgres and the API are only reachable inside Docker.

After it is running:

1. **EC2 -> Elastic IPs -> Allocate**, then **Associate** it with the instance (a stable address; free while attached to a running instance on the free tier/credits).
2. In DuckDNS set your subdomain's IP to that Elastic IP.
3. Check: `nslookup lostfound-yourname.duckdns.org` returns the Elastic IP.

---

## Part 3 - Prepare the server

```bash
chmod 400 your-key.pem
ssh -i your-key.pem ubuntu@<ELASTIC_IP>
```

On the server:

```bash
# Docker + Compose + git
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git
sudo usermod -aG docker ubuntu
exit    # log out and back in so the docker group applies
```

```bash
ssh -i your-key.pem ubuntu@<ELASTIC_IP>
docker run --rm hello-world     # should print "Hello from Docker!"

# 1 GB RAM is tight for Postgres + API; add 1 GB of swap
sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

---

## Part 4 - Get the code onto the server

The repo is private, so use a read-only **deploy key**:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/lostfound_deploy -N ""
cat ~/.ssh/lostfound_deploy.pub
```

On GitHub: repo -> **Settings -> Deploy keys -> Add deploy key**, paste it, leave "Allow write access" **off**.

```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
  IdentityFile ~/.ssh/lostfound_deploy
  IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config

git clone -b feature/flutter-handoff git@github.com:pyashraful/campus-lost-found-backend.git
cd campus-lost-found-backend
```

(Use `-b main` once the branch is merged.)

---

## Part 5 - Configure secrets

```bash
cp .env.prod.example .env.prod
# generate three secrets and paste them in:
openssl rand -hex 32     # -> POSTGRES_PASSWORD
openssl rand -hex 32     # -> SECRET_KEY
nano .env.prod
chmod 600 .env.prod
```

Fill in `DOMAIN` (your DuckDNS hostname), `POSTGRES_PASSWORD`, `SECRET_KEY`, `ADMIN_EMAIL`, and a strong `ADMIN_PASSWORD` (8+ characters, a letter and a number). `.env.prod` is git-ignored; never commit it.

---

## Part 6 - Build and start

Run all of these from the repo folder on the server. Set a shortcut first:

```bash
alias dc='docker compose -f docker-compose.prod.yml --env-file .env.prod'
dc build              # a few minutes on a micro instance
dc up -d db           # start Postgres first
```

### Create the tables and seed data (manual, as your project rules require)

```bash
dc run --rm api alembic upgrade head
dc run --rm api python -m app.scripts.seed
```

The app never creates tables itself; this is the only place the schema changes. The seed adds categories, locations and your admin user (it skips rows that already exist).

### Start everything

```bash
dc up -d
dc ps                  # db, api, caddy should be "running" (api "healthy")
dc logs -f caddy       # watch it obtain the certificate; Ctrl+C to leave
```

---

## Part 7 - Verify

From your computer:

```bash
curl https://lostfound-yourname.duckdns.org/api/v1/health
# {"status":"ok","db":"ok"}

curl https://lostfound-yourname.duckdns.org/api/v1/categories
```

Interactive API docs: `https://lostfound-yourname.duckdns.org/docs`.

---

## Part 8 - Point the Flutter app at it

```bash
flutter run --dart-define=API_BASE_URL=https://lostfound-yourname.duckdns.org
flutter build apk --dart-define=API_BASE_URL=https://lostfound-yourname.duckdns.org
```

Mobile apps ignore CORS. Only for a Flutter **web** build, set `CORS_ORIGINS=["https://your-web-origin"]` in `.env.prod`, then `dc up -d`.

---

## Part 9 - Updating later

```bash
cd ~/campus-lost-found-backend
git pull
dc build
dc run --rm api alembic upgrade head     # only if the release has a new migration
dc up -d
```

Create new migrations on your own machine (`alembic revision --autogenerate`), review and commit them, then run the upgrade on the server as above.

---

## Part 10 - Backups

```bash
# one backup
dc exec -T db pg_dump -U lostfound lostfound | gzip > ~/backup-$(date +%F).sql.gz

# copy it to your computer (run on your computer)
scp -i your-key.pem ubuntu@<ELASTIC_IP>:backup-*.sql.gz .
```

Uploaded images live in the Docker volume `uploads` on the instance disk. Terminating the instance deletes both the database and the images, so copy backups off the server.

---

## Part 11 - Shut down without leaving charges

1. `dc down` (add `-v` only if you want to delete the data).
2. **EC2 -> Instances ->** terminate the instance.
3. **Elastic IPs ->** disassociate and **release** the address.
4. **Volumes / Snapshots ->** delete anything left.
5. Check **Billing** the next day.

---

## Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| Caddy can't get a certificate | DNS does not point at the Elastic IP yet, or port 80/443 is closed in the security group. `dc logs caddy` shows the reason. |
| `502` from the site | API not healthy: `dc logs api`. Usually a wrong env value or migrations not run. |
| `relation "users" does not exist` | You skipped `dc run --rm api alembic upgrade head`. |
| `dc build` is killed / out of memory | Swap not enabled (Part 3), or retry; the micro instance is slow but should finish. |
| `permission denied` on docker | You didn't log out and back in after `usermod -aG docker`. |
| Login works locally but the app can't connect | The app must use `https://` and the DuckDNS host, passed with `--dart-define`. |
| Unexpected bill | Billing -> Bills; look for an Elastic IP, public IPv4, volumes or another region. |

## Security notes

- Keep SSH limited to your IP and never share the `.pem` key.
- `SECRET_KEY` signs login tokens. If it leaks, generate a new one and `dc up -d`; everyone is logged out.
- Postgres has no public port; keep it that way.
- Image uploads use local disk. For more than one server, or durability beyond the instance, move them to S3.
