# AOEMS

## Kuwasha (majaribio)
1. Nakili `.env.example` kuwa `.env` na ubadilishe password.
2. `docker compose up --build`
3. Fungua http://localhost:3000

## Server (HTTPS)
Elekeza domain kwenye server, fungua port 80 na 443, ongeza `DOMAIN=exams.chuo.ac.tz` kwenye `.env`, kisha:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

## Backup
    docker compose exec db pg_dump -U aoems -Fc -f /tmp/aoems.dump aoems
    docker compose cp db:/tmp/aoems.dump ./aoems.dump

Hifadhi nakala nje ya server. Ina taarifa za wanafunzi, kwa hiyo ilinde.

## Restore (inafuta data ya sasa)
    docker compose stop api web
    docker compose cp ./aoems.dump db:/tmp/aoems.dump
    docker compose exec db pg_restore -U aoems -d aoems --clean --if-exists /tmp/aoems.dump
    docker compose start api web

## Majaribio ya backend
    cd backend && pip install -r requirements.txt pytest httpx && python -m pytest
