# Workday Connector — идеальный первый запуск

Источник: `ONBOARDING_FIRST_LAUNCH_STANDARD.md`. Целевой пользователь: HR-бизнес-
партнёр/People Ops менеджер на Workday HCM.

## 1. Credential type
Двойной режим (`api_mode`): `rest_oauth` (REST OAuth client credentials, современный) ИЛИ
`wws` (Workday Web Services SOAP, легаси) — определяет, какие поля формы показывать.

## 2. Идеальный флоу
1. **Первое открытие** — `Empty` с явным выбором api_mode ДО остальной формы —
   объяснить разницу простыми словами: "REST — новее и проще, WWS — если ваш Workday
   тенант ещё не мигрировал на REST API" (типичная enterprise-ситуация с legacy
   инсталляциями).
2. **REST путь** — api_base_url (URL от администратора тенанта) + OAuth поля.
3. **WWS путь** — WSDL-ориентированные поля (аналогично Yardi по духу — SOAP-based
   legacy enterprise система).
4. **После успеха** — сводка по организации + заявки на согласование (найм/увольнение/
   перевод) — сразу, максимально actionable для People Ops.
5. **Pending approval emphasis** — заявки, ожидающие согласования дольше нормы,
   визуально доминируют.
6. **Multi-tenant** — `connection_id` уже в схеме — довести до явного переключателя,
   если у HR-консультанта несколько клиентских Workday тенантов.
7. **Ошибка "wsdl unreachable" (WWS mode)** — конкретное сообщение отдельно от ошибки
   REST OAuth, т.к. эти два режима имеют принципиально разные failure modes.

## 3. Разница с реализацией сейчас
См. `UI_COMPONENT_PLAN.md` §0.
