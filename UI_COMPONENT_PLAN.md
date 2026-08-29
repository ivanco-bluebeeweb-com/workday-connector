# Workday Connector — UI component plan

Источники: `Docs/session-notes/UI_COMPONENT_VOCABULARY.md`, `UI_INTERFACE_STANDARD.md`,
`concepts/panels.md`. Основано на функционале `workday-connector`.

## 1. Компоненты

| Экран | Примитивы | Почему именно эти |
|---|---|---|
| Sidebar (left) | `ui.Column`(align="start") + `ui.Text`(tenant) + `ui.Divider` + navigation `ui.ListItem`(Workers/Business Processes/Organizations) + `ui.Button`("App settings") | Без карточек по стандарту. |
| Worker List (center, `center_overlay=True`) | `ui.Stats`(Total workers/Pending changes) + `ui.Input`(param_name="query", placeholder="Найти сотрудника по имени/ID...", on_submit=Call) + `ui.DataTable`(name, position, department, status Badge; sortable) | `DataTable` — основной способ обзора workers, `Input` для быстрого поиска по имени/ID. |
| Worker Detail | Back-button + `ui.KeyValue`(position/manager/hire date/location — только permitted-поля) + `ui.List`(child records: relationships/assignments/names) | `KeyValue` подходит для permission-gated набора полей (Workday возвращает только разрешённые). |
| Business Process Approval Queue | `ui.DataTable`(process type, subject, initiated_by, pending step; sortable) + `ui.Row`(Button "Approve", "Deny", "Send Back") | Human-in-the-loop очередь одобрений — табличный вид с явными действиями по строке. |
| BP Event Detail | Back-button + `ui.KeyValue`(process/status) + `ui.Timeline`(available actions history) | `Timeline` отражает шаги согласования Business Process. |
| Organization List | `ui.Tree`(organizations hierarchy) | Организационная структура иерархична — `Tree` точное соответствие. |
| Workforce Snapshot | `ui.Stats`(headcount by dept) + `ui.Chart`(type="bar" — headcount by department) | Числовая сводка визуализируется столбцами. |
| Data Gaps Report | `ui.DataTable`(worker, missing fields list) | Табличный отчёт по неполным профилям сотрудников. |
| App Settings | `ui.Accordion`([Connections+Disconnect, Tenant/Auth Config]) | Централизованные настройки по стандарту. |

## 2. User flow (валидно по panel lifecycle)

1. **SESSION INIT** → `__panel__workday_sidebar` рендерит tenant + разделы,
   `auto_action` открывает Worker List.
2. Worker List: Input поиска (`on_submit=Call`) фильтрует DataTable → клик на
   строку → `ui.Call(worker_id=...)` → Worker Detail на том же center handler.
3. Business Process Approval Queue: клик на строку → BP Event Detail (параметр
   `event_id`) → "Approve"/"Deny"/"Send Back" — прямой Call (это явное HR-решение,
   контекст самой очереди уже служит подтверждением намерения).
4. Organization List: `Tree` — раскрытие узла через встроенный expand, клик на
   лист дерева → `ui.Call(org_id=...)` открывает связанный Worker List, отфильтрованный
   по организации.
5. App Settings — единственная точка входа через кнопку в сайдбаре.

## 3. Экраны (конкретно, по файлам `panels.py`)

1. `workday_sidebar` (`slot="left"`) — навигация, App settings button.
2. `workday_center` (`slot="center"`, `center_overlay=True`) — параметризован
   `view` (workers/worker_detail/approvals/bp_detail/organizations/snapshot/gaps).
3. `workday_settings` (`slot="center"`, `panels_settings.py`) — Accordion с
   Connections/Tenant Config.
