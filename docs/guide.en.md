# Xray Proxy configuration

[← Start the proxy](../README.en.md) · [Русский](guide.ru.md) · **English**

## Subscription and servers

Before the first start, set only one URL in `.env`.

- `SUBSCRIPTION_URL` is the HTTP(S) address of a server list. Put one URL on each line. The list can use Base64 encoding.
- `VPN_URL` is the URL of one server. The panel adds this server only if the list is empty.

The panel accepts VLESS, VMess (Base64 JSON), Trojan, Shadowsocks without plugins, SOCKS, and HTTP(S).

To change the subscription, enter the new URL in **Подписка** (Subscription). Click **Загрузить / обновить** (Load / Update). To update the current list, leave the field empty. The panel reads the saved URL from the `xray-state` volume.

Click **Проверить все** (Test all) to measure the response times. Select a server. Click **Подключить** (Connect). When you change servers, Xray closes all current connections and resets the counters.

By default, the proxy stays off after a restart. For automatic connection, select **Восстанавливать последнее подключение при запуске** (Restore the last connection at startup). This setting also applies after a manual disconnection.

## Access

Compose publishes ports only on `127.0.0.1`. The password protects the panel and the API. The proxy ports and the metrics endpoint have no password.

| Host port | Container port | Service |
| --- | --- | --- |
| 8084 | 8084 | Panel and API |
| 8082 | 10809 | HTTP |
| 8083 | 10810 | SOCKS5 |
| 9550 | 9550 | Prometheus `/metrics` |

For clients on a trusted LAN, set `PROXY_BIND_IP` in `.env` to the LAN IPv4 address of the host. This setting changes the address for ports 8082 and 8083 only. Restrict access to these ports.

For access from a different computer, use an SSH tunnel.

```bash
ssh -N -L 8084:127.0.0.1:8084 user@docker-host
```

To use existing Docker networks `nginx-proxy-net` and `proxy-net`, include the second Compose file. Keep authentication on. Other containers on these networks can access the container ports.

```bash
docker compose -f docker-compose.yaml -f docker-compose.networks.yaml up -d --build
```

In Nginx Proxy Manager, set the destination to `http://xray-proxy:8084`. Include both files in subsequent Compose commands.

## Checks

```bash
docker compose ps
docker compose logs --tail=50 xray-proxy
curl --noproxy '*' -fsS http://127.0.0.1:8084/health
curl --noproxy '' -fsSI -x http://127.0.0.1:8082 https://pypi.org/simple/
```

The first three commands check the panel. The last command checks access to PyPI through the selected server. If you get `403`, check your permissions. Try a different server.

The default user name is `admin` (`PANEL_USER`). A session ends after 12 hours, at logout, or when the panel restarts. Keep `.env` and all backups of `xray-state` private. To stop the service and keep the data, run `docker compose down`.

## Grafana

[Dashboard JSON](../grafana/xray-proxy.json) · [Screenshot with test traffic](images/grafana.png)

If you upgrade Xray Proxy, run `docker compose up -d --build` to rebuild the container.

1. Add this job to `scrape_configs` in Prometheus or vmagent. This example uses a collector on the Xray host.

   ```yaml
   scrape_configs:
     - job_name: xray-proxy
       scrape_interval: 15s
       static_configs:
         - targets: ["127.0.0.1:9550"]
   ```

2. If the collector and Xray share a Docker network, change the target to `xray-proxy:9550`.
3. Reload the collector configuration.
4. In Grafana, go to **Dashboards → New → Import dashboard**.
5. Upload `grafana/xray-proxy.json`.
6. Select the **Prometheus** data source for your Prometheus or VictoriaMetrics server.
7. Click **Import**.

Use **Job** and **Instance** to select a proxy. **Exporter** shows the status of the last scrape of `/metrics`. **Xray Stats API** shows the status of the statistics API. When the proxy is disconnected, **OFFLINE** is normal.

The graphs show bytes per second. The volume estimates use the `proxy-out` counters for the selected time range. After you connect to a server, wait for two scrapes.
