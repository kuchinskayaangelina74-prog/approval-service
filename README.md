# Approval Service

Сервис согласования контента (публикаций, сценариев и правок) с изоляцией данных между воркспейсами, аудит-логом истории и защитой от дублей (идемпотентностью).

## Как запустить проект

Запуск приложения и базы данных PostgreSQL в Docker-контейнерах:
```bash
docker compose up -d --build
```

- **Интерактивная документация (Swagger):** http://localhost:8000/docs
- **Проверка здоровья (Health check):** http://localhost:8000/health


## Запуск автотестов

Запуск тестов в изолированной базе данных SQLite в памяти:
```bash
DATABASE_URL=sqlite:///:memory: python -m pytest tests/ -v
```


## Примеры запросов для проверки (cURL)

### 1. Создание новой заявки
```bash
curl -X POST "http://localhost:8000/api/v1/workspaces/workspace_123/approval-requests" \
     -H "Content-Type: application/json" \
     -H "X-Workspace-Id: workspace_123" \
     -H "X-User-Id: user_creator_7" \
     -H "X-User-Permissions: approval.create" \
     -H "X-Idempotency-Key: idemp-key-001" \
     -d '{
       "sourceType": "publication",
       "sourceId": "pub_999",
       "title": "Instagram reel draft",
       "description": "Тестовое описание заявки",
       "reviewerUserIds": ["reviewer_bob", "reviewer_alice"]
     }'
```

### 2. Согласование заявки ревьюером
*(Замените `{id}` на UUID, который вернулся при создании)*
```bash
curl -X POST "http://localhost:8000/api/v1/workspaces/workspace_123/approval-requests/{id}/approve" \
     -H "X-Workspace-Id: workspace_123" \
     -H "X-User-Id: reviewer_bob" \
     -H "X-User-Permissions: approval.decide"
```

### 3. Отклонение заявки ревьюером
```bash
curl -X POST "http://localhost:8000/api/v1/workspaces/workspace_123/approval-requests/{id}/reject" \
     -H "Content-Type: application/json" \
     -H "X-Workspace-Id: workspace_123" \
     -H "X-User-Id: reviewer_alice" \
     -H "X-User-Permissions: approval.decide" \
     -d '{"reason": "Плохое качество звука"}'
```

### 4. Получение списка всех заявок воркспейса
```bash
curl -X GET "http://localhost:8000/api/v1/workspaces/workspace_123/approval-requests" \
     -H "X-Workspace-Id: workspace_123" \
     -H "X-User-Id: user_creator_7" \
     -H "X-User-Permissions: approval.read"
```
