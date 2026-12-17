# Install and run DocKit

## Requirements

Install [Git](https://git-scm.com/downloads) and [Docker with Compose v2](https://docs.docker.com/compose/install/). On Windows start Docker Desktop in Linux container mode. On macOS start Docker Desktop. On Linux start Docker Engine with the Compose plugin. Docker builds the frontend, API, database, queue, worker, cleanup process, native converter and AI gateway. No separate Python, Node or Office installation is required for this route.

Sign in to GitHub with repository access and clone the project, or use Code → Download ZIP and open the extracted folder containing docker-compose.yml.

```sh
git clone https://github.com/iasvenu07/DocKit.git
cd DocKit
docker version
docker compose version
```

## First launch

Run only one of these blocks. Both create an ignored .env file if missing. Keep the same password for the lifetime of the database volume.

### Windows PowerShell

```powershell
if (!(Test-Path .env)) {
  $password = [guid]::NewGuid().ToString("N")
  (Get-Content .env.example) -replace '^POSTGRES_PASSWORD=$', "POSTGRES_PASSWORD=$password" | Set-Content .env -Encoding ascii
}
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://localhost:8080/health
```

### Linux and macOS with OpenSSL

```sh
umask 077
if [ ! -e .env ]; then
  password=$(openssl rand -hex 24) && sed "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$password/" .env.example > .env
fi
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
curl -fsS http://localhost:8080/health
```

Expect a status of ok. Open [DocKit](http://localhost:8080) using localhost to match ORIGIN. Select Merge PDF, add two sample PDFs, arrange them, run the tool, download the result and press Delete files. Check [the native engine smoke test](README.md#check-the-native-engines) separately. Health checks cover database and cache connectivity.

## Configuration

- POSTGRES_PASSWORD is required. Use URL-safe characters. Environment values exported in your shell take precedence over .env.
- ORIGIN must match the browser origin exactly. To change ports, update both the host port in docker-compose.yml and ORIGIN, then recreate the stack.
- OPENAI_API_KEY is optional. Set it privately in .env for AI requests and rerun docker compose up -d --wait. Provider charges and third-party processing apply. See [privacy details](README.md#third-party-processing-and-consent). OPENAI_MODEL selects the model.
- Edit config.json to adjust limits, expiry and rate controls. Rebuild with docker compose up -d --build --wait.
- Never share .env, job links, rendered Compose configuration or raw request headers. Keep the default loopback binding.

## Daily use and recovery

```sh
docker compose stop
docker compose start
docker compose ps
docker compose logs --tail 60 api worker converter intelligence
```

Use docker compose down to remove containers while retaining volumes. Avoid the -v flag unless you intend to erase stored data. To update a clean checkout, run git pull --ff-only then docker compose up -d --build --wait. Let active jobs finish before restarting. Cleanup resumes after startup.

| Symptom | Check |
|---|---|
| Cannot connect to daemon | Start Docker and retry docker version. |
| Port 8080 busy | Stop the other local preview or change the port and ORIGIN together. |
| Upload rejected with 403 | Use the configured origin and check proxy headers. |
| Database authentication failed | Restore the password used when the database was initialized. |
| Job stays queued | Inspect worker, Redis and API status and worker logs. |
| OCR or Office fails | Check converter health and run the native smoke test. Try fewer pages. |
| AI unavailable | Check key configuration, quota, model access and gateway connectivity. OCR scans before submitting. |
| Rate limit reached | Wait one minute before resubmitting. |

## Development and verification

For source development use Python 3.12, Node 22.22, npm, make and Linux or WSL. From the project root run the following in a fresh checkout.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
make setup
make lint
make test
npm --prefix web run build
make benchmark
```

See [development services](README.md#development) for Redis and worker startup, [test matrix](TESTING.md) for browser tests and recorded limitations, and [API details](README.md#api) for integrations. Run make benchmark-container against a running Compose stack. GitHub Actions runs the checks on pushes and pull requests. Review the [security model](README.md#security-and-known-limitations) before any public deployment.
