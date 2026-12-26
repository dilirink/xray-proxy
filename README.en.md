# Xray Proxy

[Русский](README.md) · **English**

Xray Proxy is a local HTTP and SOCKS5 proxy. Use it in Russia to download libraries, Docker images, Terraform modules, and Terraform providers.

Some repositories block Russian IP addresses and return `403 Forbidden`. Select a server that can access the repository. The proxy cannot give you account permissions.

<img src="docs/images/dashboard.png" width="680" alt="Xray panel with sample servers, response times, and traffic counters">

<details>
<summary>Login screen and animation after a successful login</summary>

<p>
  <img src="docs/images/login.png" width="49%" alt="Login form">
  <img src="docs/images/login.gif" width="49%" alt="Login confirmation animation">
</p>
</details>

<details>
<summary>Grafana · transfer rates and volume</summary>

<img src="docs/images/grafana.png" width="680" alt="Grafana dashboard with HTTP and SOCKS5 test traffic">
</details>

## Start the proxy

You need Docker with Compose, an x86-64 host, and a subscription URL or a server URL.

1. In the project directory, run `cp -n config/.env.example .env`.
2. In `.env`, set `PANEL_PASSWORD` to a unique password.
3. Set `SUBSCRIPTION_URL` to your subscription URL or `VPN_URL` to your server URL.
4. Run `docker compose up -d --build`.
5. Log in to the [panel](http://127.0.0.1:8084) as `admin` with the password from `.env`.
6. Select a server.
7. Click **Подключить** (Connect).

## Download files

On the same host, use HTTP at `127.0.0.1:8082` or SOCKS5 at `127.0.0.1:8083`.

```bash
pip download --proxy http://127.0.0.1:8082 requests
HTTPS_PROXY=http://127.0.0.1:8082 terraform init
```

For `docker pull`, set the [Docker Engine proxy](https://docs.docker.com/engine/daemon/proxy/) to `http://127.0.0.1:8082`.

## Login and animation

Both functions are on by default. Change the applicable setting in `.env`.

| Setting | Effect |
| --- | --- |
| `PANEL_AUTH_ENABLED=false` | The panel and API require no password. Use this setting only on a trusted network. |
| `PANEL_LOGIN_ANIMATION=false` | The panel opens immediately after login. |

Run `docker compose up -d` to apply the changes.

[Subscriptions, Docker networks, and troubleshooting](docs/guide.en.md) · [Grafana dashboard](docs/guide.en.md#grafana) · [JSON](grafana/xray-proxy.json)
