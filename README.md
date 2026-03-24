# Асинхронный сервис процессинга платежей

## Запуск
1. В корне проекта:
   - `docker compose up --build`
2. API доступен по адресу:
   - `http://localhost:8000/docs`

## API
### Создание платежа
`POST /api/v1/payments`

Заголовки:
- `X-API-Key: change_me`
- `Idempotency-Key: <unique-key>`

Тело:
```json
{
  "amount": "10",
  "currency": "RUB",
  "description": "test payment",
  "metadata": { "order_id": "123" },
  "webhook_url": "http://example.com/webhook"
}
```

Пример на PowerShell:
```powershell
curl -Method POST "http://localhost:8000/api/v1/payments" `
  -Headers @{ "X-API-Key"="change_me"; "Idempotency-Key"="12345" } `
  -ContentType "application/json" `
  -Body '{"amount":"10","currency":"RUB","description":"test payment","metadata":{"order_id":"123"},"webhook_url":"http://example.com/webhook"}'
```

Пример на bash:
```bash
curl -X POST "http://localhost:8000/api/v1/payments" \
  -H "X-API-Key: change_me" \
  -H "Idempotency-Key: 12345" \
  -H "Content-Type: application/json" \
  -d '{"amount":"10","currency":"RUB","description":"test payment","metadata":{"order_id":"123"},"webhook_url":"http://example.com/webhook"}'
```

### Получение платежа
`GET /api/v1/payments/{payment_id}`

Заголовок:
- `X-API-Key: change_me`

## Очереди
- `payments.new` - обработка платежа
- `payments.new.dlq` - сообщения, не обработанные после 3 попыток

## Вебхук
Сервис отправляет webhook с результатом:
```json
{ "payment_id": "...", "status": "succeeded/failed" }
```

## Идемпотентность и Outbox
- При `POST /api/v1/payments` используется заголовок `Idempotency-Key` . Повторный запрос вернёт существующий `payment_id`
- Внутри транзакции создаются `payments` и запись `outbox`. Consumer публикует события из `outbox` в RabbitMQ, обеспечивая доставку события `payments.new`

## Retry и DLQ
- Consumer отправляет webhook
- При ошибке доставки webhook сообщение повторяется 3 раза с экспоненциальной задержкой
- После 3-ей неудачи сообщение публикуется в `payments.new.dlq`

