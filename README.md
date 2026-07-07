# CRM V2

Serwerowy CRM inspirowany widokiem kanban z Bitrix24. Aplikacja nie wymaga zewnetrznego frontendu ani osobnego API gateway: jeden proces Pythona serwuje UI, endpointy JSON i zapisuje dane w SQLite.

## Funkcje

- kanban deali z etapami, wartosciami, prawdopodobienstwem i drag-and-drop
- tworzenie, edycja, przenoszenie i usuwanie deali
- firmy, kontakty, zadania, notatki i dziennik aktywnosci
- podsumowanie pipeline, wazonego pipeline, otwartych deali i zadan po terminie
- trwały zapis danych po stronie serwera w SQLite
- seed danych demonstracyjnych przy pierwszym uruchomieniu
- testy jednostkowe dla glownego flow CRM

## Uruchomienie lokalne

Wymagany jest Python 3.11 lub nowszy. Projekt uzywa tylko biblioteki standardowej.

```bash
python app.py --host 0.0.0.0 --port 8000
```

Adres aplikacji:

```text
http://localhost:8000
```

Baza danych powstanie automatycznie w `data/crm.sqlite3`. Mozesz wskazac inna lokalizacje:

```bash
CRM_DB_PATH=/var/lib/crm-v2/crm.sqlite3 python app.py --host 0.0.0.0 --port 8000
```

## Docker

```bash
docker compose up --build
```

Po starcie aplikacja jest dostepna pod `http://localhost:8000`.

## Testy

```bash
python -m unittest discover -s tests -v
```

## Endpointy API

- `GET /api/state` - pelny stan CRM
- `POST /api/deals`, `PATCH /api/deals/{id}`, `DELETE /api/deals/{id}`
- `POST /api/companies`, `PATCH /api/companies/{id}`, `DELETE /api/companies/{id}`
- `POST /api/contacts`, `PATCH /api/contacts/{id}`, `DELETE /api/contacts/{id}`
- `POST /api/tasks`, `PATCH /api/tasks/{id}`, `DELETE /api/tasks/{id}`
- `POST /api/notes`
- `GET /healthz`
