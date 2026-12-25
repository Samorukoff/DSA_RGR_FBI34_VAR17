![CI/CD](https://github.com/Samorukoff/DSA_RGR_FBI34_VAR17/actions/workflows/pipeline.yml/badge.svg?branch=main)
# Редакция онлайн-издания

РГЗ, вариант 17.

## Запуск

```powershell
$env:POSTGRES_PASSWORD = Read-Host "Пароль PostgreSQL"
docker compose up -d --build
```

Swagger: http://localhost:8000/docs

Проверка работоспособности: http://localhost:8000/health

## Проверка

```powershell
docker compose ps -a
docker compose exec app python -m scripts.smoke_test
```

## Остановка

```powershell
docker compose down
```
