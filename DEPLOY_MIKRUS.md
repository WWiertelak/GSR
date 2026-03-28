# Deploy Na Mikrusie + Cloudflare Tunnel

Ten wariant jest przygotowany pod Mikrusa z Dockerem i zakłada:

- frontend jako statyczny build na `nginx`,
- backend FastAPI za reverse proxy pod `/api`,
- SQLite zamiast Postgresa, żeby oszczędzić RAM na małym VPS-ie,
- dostęp z internetu przez Cloudflare Tunnel, bez wystawiania publicznego portu aplikacji.

Jeżeli masz bardzo małego Mikrusa typu `frog` albo środowisko bez Dockera, ten wariant może być za ciężki.

## 1. Przygotowanie serwera

Zaloguj się na Mikrusa i wejdź do katalogu z projektem:

```bash
ssh root@TWOJ_HOST -p TWOJ_PORT
cd /srv
git clone TWOJ_REPO_URL GSR
cd GSR
```

Jeżeli repo masz już na serwerze:

```bash
cd /srv/GSR
git pull
```

Sprawdź, czy Docker i Compose są dostępne:

```bash
docker --version
docker compose version
```

## 2. Konfiguracja produkcyjna

Skopiuj plik środowiskowy:

```bash
cp app/.env.prod.example app/.env.prod
```

Edytuj:

```bash
nano app/.env.prod
```

Minimalna konfiguracja:

```dotenv
WEB_BIND=127.0.0.1
WEB_PORT=8080
VITE_API_URL=/api
DATABASE_URL=sqlite:////app/storage/gsr.db
MAX_UPLOAD_MB=100
CORS_ORIGINS=https://twoja-domena.pl,https://www.twoja-domena.pl
```

Najważniejsze:

- `WEB_BIND=127.0.0.1` zostawia aplikację tylko lokalnie na VPS-ie,
- `WEB_PORT=8080` to port, do którego będzie wpinał się `cloudflared`,
- `VITE_API_URL=/api` powoduje, że frontend gada z backendem przez ten sam host,
- `DATABASE_URL` wskazuje na SQLite zapisany w `app/storage`.

## 3. Start aplikacji

Zbuduj i uruchom kontenery:

```bash
docker compose --env-file app/.env.prod -f app/docker-compose.prod.yml up -d --build
```

Sprawdź status:

```bash
docker compose --env-file app/.env.prod -f app/docker-compose.prod.yml ps
docker compose --env-file app/.env.prod -f app/docker-compose.prod.yml logs -f --tail=100
```

Szybki test lokalny na VPS-ie:

```bash
curl http://127.0.0.1:8080/
curl http://127.0.0.1:8080/api/health
```

Jeżeli dostaniesz HTML na pierwszej komendzie i `{"status":"ok"}` na drugiej, aplikacja działa poprawnie.

## 4. Instalacja cloudflared na Mikrusie

Na serwerze:

```bash
wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
sudo dpkg -i cloudflared-linux-amd64.deb
rm cloudflared-linux-amd64.deb
cloudflared --version
```

## 5. Logowanie do Cloudflare i certyfikat CLI

Na swoim komputerze lokalnym:

```bash
brew install cloudflared
cloudflared tunnel login
```

Po zalogowaniu skopiuj certyfikat na VPS:

```bash
ssh root@TWOJ_HOST -p TWOJ_PORT "mkdir -p /root/.cloudflared"
scp -P TWOJ_PORT ~/.cloudflared/cert.pem root@TWOJ_HOST:/root/.cloudflared/cert.pem
```

## 6. Utworzenie tunelu

Na VPS-ie:

```bash
cloudflared tunnel create gsr-app
```

Zapisz `TUNNEL_UUID`, który pojawi się w odpowiedzi.

Dodaj rekord DNS dla domeny głównej:

```bash
cloudflared tunnel route dns gsr-app twoja-domena.pl
```

Opcjonalnie dodaj `www`:

```bash
cloudflared tunnel route dns gsr-app www.twoja-domena.pl
```

## 7. Konfiguracja usługi tunnel

Na VPS-ie utwórz plik:

```bash
sudo mkdir -p /etc/cloudflared
sudo nano /etc/cloudflared/config.yml
```

Wklej:

```yaml
tunnel: TUNNEL_UUID
credentials-file: /root/.cloudflared/TUNNEL_UUID.json

ingress:
  - hostname: twoja-domena.pl
    service: http://localhost:8080
  - hostname: www.twoja-domena.pl
    service: http://localhost:8080
  - service: http_status:404
```

Jeżeli używasz tylko jednej domeny, usuń wpis `www`.

## 8. Uruchomienie tunnel jako usługi

Na VPS-ie:

```bash
sudo cloudflared service install
sudo systemctl enable --now cloudflared
sudo systemctl status cloudflared --no-pager
sudo journalctl -u cloudflared -f
```

Po chwili domena powinna już kierować na aplikację.

## 9. Codzienna obsługa

Restart aplikacji:

```bash
cd /srv/GSR
docker compose --env-file app/.env.prod -f app/docker-compose.prod.yml restart
```

Deploy po zmianach:

```bash
cd /srv/GSR
git pull
docker compose --env-file app/.env.prod -f app/docker-compose.prod.yml up -d --build
```

Logi:

```bash
docker compose --env-file app/.env.prod -f app/docker-compose.prod.yml logs -f --tail=100
sudo journalctl -u cloudflared -f
```

## 10. Najczęstsze problemy

`curl http://127.0.0.1:8080/api/health` nie działa:

- sprawdź `docker compose ... logs`,
- upewnij się, że oba kontenery są w stanie `Up`,
- sprawdź, czy build frontendu przeszedł bez błędów.

Domena pokazuje błąd `1016` albo `502`:

- sprawdź, czy tunnel działa: `sudo systemctl status cloudflared`,
- sprawdź, czy wpis DNS został utworzony przez `cloudflared tunnel route dns`,
- sprawdź, czy `service: http://localhost:8080` zgadza się z `WEB_PORT`.

Po restarcie serwera aplikacja nie wraca:

- sprawdź `docker compose ps`,
- upewnij się, że kontenery mają `restart: unless-stopped`,
- sprawdź usługę `cloudflared`.
