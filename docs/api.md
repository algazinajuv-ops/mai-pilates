# Подключение интерфейса

Базовый адрес `http://127.0.0.1:8000`. Локальная документация `/docs`, схема `/openapi.json`. JSON в UTF-8. Даты `YYYY-MM-DD`. Создание возвращает 201, чтение и изменение 200, удаление отметки 204. Ошибки 404 (не найдено), 409 (конфликт), 422 (неверные поля). Формат ошибки `{"detail":"Описание ошибки"}`.

В запросах списка указывайте `semester_id`. `student_id` постоянный, `enrollment_id` меняется каждый семестр. Для занятия нужен второй номер. Примеры вымышленные.

## Семестры

| Метод и путь | Что делает |
| --- | --- |
| GET /health | Проверить доступность |
| GET /semesters | Все периоды, включая архив. Текущий помечен `is_current` |
| POST /semesters | Создать открытый период |
| GET, PATCH /semesters/{id} | Получить или изменить параметры |
| PUT /semesters/{id}/current | Выбрать текущим |
| POST /semesters/{id}/finish | Завершить |
| POST /semesters/{id}/archive | Архивировать завершённый |
| GET, PATCH /semesters/{id}/settings | Нормы и предупреждения |
| GET, PUT /semesters/{id}/review | Получить вопросы или задать `{"state":"deferred"}`, `pending` либо `done` |
| POST /semesters/{id}/transfer | Перенести активных в указанный целевой период один раз |

```json
{"academic_year":2026,"season":"spring","starts_on":"2027-02-01","ends_on":"2027-06-30"}
```

`academic_year` — первый год учебного года. Сезоны `autumn` и `spring`. Даты в примере условные. Для переноса передайте `{"source_id":1,"confirm_promotion":true}`. Для весны достаточно `source_id`. Новые настройки задавайте для целевого периода.

```json
{"first_year":20,"senior":10,"allow_double":true,"warning_months":1}
```

## Карточки

| Метод и путь | Что делает |
| --- | --- |
| GET /institutes | Справочник кодов |
| GET /groups/parse?group=М8О-104-БВ-26 | Предложить институт и курс |
| POST /students | Создать карточку и запись вместе |
| GET /students?semester_id=1 | Список с расчётами |
| GET /students/{id} | Карточка со всеми семестрами |
| PATCH /students/{id} | Исправить `full_name` |
| GET /students/{id}/attendance | История, необязательный `semester_id` |
| POST /enrollments | Включить существующую студентку по `student_id` вместо `full_name` |
| PATCH /enrollments/{id} | Изменить группу, институт, курс, заметку, статус или архив |
| PUT /enrollments/{id}/result | `{"result":"passed"}`, `failed` или `null` для сброса |

```json
{"full_name":"Учебная Пример А","semester_id":1,"group":"М8О-104-БВ-26"}
```

Для ручной правки передайте `{"group":"Особая","institute":"8","course":1,"notes":"Уточнено","status":"active","archived":false}`. Статусы `active`, `inactive`, `graduated`, `unknown`. Для восстановления задайте `archived:false` и `status:"active"`.

## Занятия

- `POST /lessons` с `{"semester_id":1,"date":"2027-02-10"}`. Список `GET /lessons?semester_id=1`.
- `GET /lessons/{id}/attendance` возвращает сохранённые отметки.
- `PUT /lessons/{id}/attendance/{enrollment_id}` с `{"points":2}` заменяет отметку. `DELETE` по тому же адресу отменяет её.
- `PUT /lessons/{id}/attendance` изменяет перечисленные строки одной транзакцией. Пропущенные остаются как были, ноль удаляет отметку.

```json
{"marks":[{"enrollment_id":1,"points":1},{"enrollment_id":2,"points":0}]}
```

## Предупреждения и отчёты

`GET /warnings?semester_id=1&order=desc` запрашивайте при открытии журнала и смене даты. Доступны `institute` и сортировка `asc` или `desc` по недостаче.

`GET /reports` и `GET /reports.xlsx` принимают те же параметры, что `GET /students`. Обязателен `semester_id`. Фильтры `q` (часть ФИО), `institute`, `group`, `course`, `status`, `archived`, `met`, `result` (passed, failed, unset). Без фильтра по архиву список включает все записи. Для рабочего журнала задайте `archived=false&status=active`. Поля расчёта — `actual_visits`, `earned_visits`, `required_visits`, `missing`, `met`.
