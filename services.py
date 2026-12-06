import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import aiohttp
from bs4 import BeautifulSoup

UA = "PROBE-X/1.0 (+public-source-checker)"
TIMEOUT = aiohttp.ClientTimeout(total=9, connect=4)
MAX_BODY = 600_000

def _resolve_public(host: str):
    try:
        records = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError("Домен не найден или DNS временно недоступен.")
    ips = sorted({item[4][0] for item in records})
    if not ips:
        raise ValueError("Не удалось получить IP-адрес домена.")
    for raw in ips:
        ip = ipaddress.ip_address(raw)
        if not ip.is_global:
            raise ValueError("Запрос к локальным, служебным или приватным адресам запрещён.")
    return ips

def safe_target(value: str, require_scheme=False):
    raw = value.strip()
    candidate = raw if "://" in raw else "https://" + raw
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Укажи корректный публичный домен или URL.")
    if parsed.username or parsed.password:
        raise ValueError("Ссылки с логином или паролем не принимаются.")
    host = parsed.hostname.rstrip(".").lower()
    if host in ("localhost",) or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Локальные адреса запрещены.")
    try:
        _resolve_public(host)
    except ValueError:
        raise
    except Exception:
        raise ValueError("Не удалось проверить адрес назначения.")
    return candidate, parsed, host

async def public_search(query: str):
    params = {"q": query, "kl": "wt-wt"}
    headers = {"User-Agent": UA}
    async with aiohttp.ClientSession(timeout=TIMEOUT, headers=headers) as session:
        async with session.get("https://html.duckduckgo.com/html/", params=params) as resp:
            if resp.status != 200:
                raise ValueError("Поисковый сервис временно недоступен.")
            body = await resp.content.read(MAX_BODY)
    soup = BeautifulSoup(body, "html.parser")
    results = []
    for item in soup.select(".result"):
        link = item.select_one(".result__a")
        snippet = item.select_one(".result__snippet")
        if not link:
            continue
        href = link.get("href", "")
        if not href.startswith("http"):
            continue
        results.append({
            "title": link.get_text(" ", strip=True),
            "url": href,
            "snippet": snippet.get_text(" ", strip=True) if snippet else ""
        })
        if len(results) >= 8:
            break
    return results

async def inspect_domain(value: str):
    _, parsed, host = safe_target(value)
    ips = _resolve_public(host)
    lines = [
        "🌐 <b>Проверка домена</b>",
        f"Домен: <code>{host}</code>",
        "IP-адреса: " + ", ".join(f"<code>{x}</code>" for x in ips[:5]),
        f"Схема: <code>{parsed.scheme}</code>",
        f"Порт: <code>{parsed.port or (443 if parsed.scheme == 'https' else 80)}</code>",
        "Статус: DNS разрешается; адреса публичные."
    ]
    return "\n".join(lines)

async def inspect_url(value: str):
    url, parsed, host = safe_target(value)
    # No automatic redirects: each redirect would need a fresh public-IP validation.
    headers = {"User-Agent": UA, "Range": f"bytes=0-{MAX_BODY - 1}"}
    async with aiohttp.ClientSession(timeout=TIMEOUT, headers=headers) as session:
        async with session.get(url, allow_redirects=False) as resp:
            content_type = resp.headers.get("Content-Type", "не указан").split(";")[0][:100]
            server = resp.headers.get("Server", "не раскрывается")[:100]
            location = resp.headers.get("Location")
            lines = [
                "🔗 <b>Проверка ссылки</b>",
                f"Хост: <code>{host}</code>",
                f"HTTP: <code>{resp.status}</code>",
                f"Тип содержимого: <code>{content_type}</code>",
                f"Сервер: <code>{server}</code>",
                f"HTTPS: <code>{'да' if parsed.scheme == 'https' else 'нет'}</code>",
            ]
            if location:
                lines.append("Перенаправление: обнаружено (автоматически не открывалось).")
            return "\n".join(lines)
