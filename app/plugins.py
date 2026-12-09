def get_plugins(*, ai_enabled: bool) -> list[dict]:
    """Return user-visible modules and their current configuration state."""
    return [
        {"id":"ai","name":"AI-помощник","description":"Чат с AI через совместимый API OpenAI.","enabled":ai_enabled,"status":"Активен" if ai_enabled else "Нужен API-ключ"},
        {"id":"referrals","name":"Реферальная система","description":"Персональные ссылки и учёт приглашённых пользователей.","enabled":True,"status":"Активен"},
        {"id":"broadcasts","name":"Рассылки","description":"Сообщения только пользователям, которые явно включили согласие.","enabled":True,"status":"Активен"},
        {"id":"admin","name":"Админ-панель","description":"Статистика и управление рассылками для ADMIN_ID.","enabled":True,"status":"Активен"},
        {"id":"funpay","name":"FunPay","description":"Подключение отложено до проверки безопасной схемы интеграции.","enabled":False,"status":"Пока не подключён"},
    ]
