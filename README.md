# Xray Proxy

**Русский** · [English](README.en.md)

Локальный HTTP- и SOCKS5-прокси для скачивания библиотек, образов Docker, модулей и провайдеров Terraform из России.

Если репозиторий блокирует российские IP-адреса и возвращает `403 Forbidden`, выберите сервер с доступом к нему. Если нужны права на скачивание, прокси их не заменит.

<img src="docs/images/dashboard.png" width="680" alt="Панель Xray с тестовыми серверами, задержкой и счётчиками трафика">

<details>
<summary>Вход в панель и анимация после успешного входа</summary>

<p>
  <img src="docs/images/login.png" width="49%" alt="Форма входа">
  <img src="docs/images/login.gif" width="49%" alt="Анимация подтверждения входа">
</p>
</details>

<details>
<summary>Grafana · скорость и объём трафика</summary>

<img src="docs/images/grafana.png" width="680" alt="Дашборд Grafana с тестовым трафиком HTTP и SOCKS5">
</details>

## Запуск

Нужны Docker с Compose, хост x86-64 и своя подписка или ссылка на сервер.

1. В каталоге проекта выполните `cp -n config/.env.example .env`.
2. В `.env` задайте уникальный пароль `PANEL_PASSWORD`.
3. Укажите адрес подписки в `SUBSCRIPTION_URL` или ссылку на сервер в `VPN_URL`.
4. Выполните `docker compose up -d --build`.
5. Войдите в [панель](http://127.0.0.1:8084) как `admin` с паролем из `.env`.
6. Выберите сервер.
7. Нажмите **Подключить**.

## Скачивание

На этом же хосте используйте HTTP `127.0.0.1:8082` или SOCKS5 `127.0.0.1:8083`.

```bash
pip download --proxy http://127.0.0.1:8082 requests
HTTPS_PROXY=http://127.0.0.1:8082 terraform init
```

Для `docker pull` укажите `http://127.0.0.1:8082` в [настройках прокси Docker Engine](https://docs.docker.com/engine/daemon/proxy/).

## Вход и анимация

Обе функции включены по умолчанию. Измените нужную строку в `.env`.

| Настройка | Результат |
| --- | --- |
| `PANEL_AUTH_ENABLED=false` | Панель и API доступны без пароля. Используйте только в доверенной сети. |
| `PANEL_LOGIN_ANIMATION=false` | Панель открывается сразу после входа. |

Примените изменения командой `docker compose up -d`.

[Подписки, сети Docker и диагностика](docs/guide.ru.md) · [Дашборд Grafana](docs/guide.ru.md#grafana) · [JSON](grafana/xray-proxy.json)
