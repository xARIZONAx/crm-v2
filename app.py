from __future__ import annotations

import argparse
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "crm.sqlite3"
STATIC_DIR = BASE_DIR / "static"


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def db_path() -> Path:
    return Path(os.getenv("CRM_DB_PATH", DEFAULT_DB_PATH))


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def open_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS stages (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    color TEXT NOT NULL,
    position INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS companies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    nip TEXT,
    email TEXT,
    phone TEXT,
    website TEXT,
    city TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    company_id TEXT REFERENCES companies(id) ON DELETE SET NULL,
    position TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deals (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    company_id TEXT REFERENCES companies(id) ON DELETE SET NULL,
    contact_id TEXT REFERENCES contacts(id) ON DELETE SET NULL,
    stage_id TEXT NOT NULL REFERENCES stages(id) ON DELETE RESTRICT,
    value REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'PLN',
    probability INTEGER NOT NULL DEFAULT 50,
    source TEXT,
    owner TEXT NOT NULL DEFAULT 'Handlowiec',
    expected_close TEXT,
    description TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    deal_id TEXT REFERENCES deals(id) ON DELETE CASCADE,
    contact_id TEXT REFERENCES contacts(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    priority TEXT NOT NULL DEFAULT 'normal',
    owner TEXT NOT NULL DEFAULT 'Handlowiec',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    deal_id TEXT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT 'Handlowiec',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    details TEXT,
    created_at TEXT NOT NULL
);
"""


DEFAULT_STAGES = [
    ("new", "Nowe", "#2f80ed"),
    ("qualified", "Kwalifikacja", "#00a3a3"),
    ("offer", "Oferta", "#f2994a"),
    ("negotiation", "Negocjacje", "#9b51e0"),
    ("won", "Wygrane", "#27ae60"),
]


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def public_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def init_db(seed: bool = True) -> None:
    with open_db() as conn:
        conn.executescript(SCHEMA)
        if seed and conn.execute("SELECT COUNT(*) FROM stages").fetchone()[0] == 0:
            seed_database(conn)


def seed_database(conn: sqlite3.Connection) -> None:
    now = utcnow()
    for position, (stage_id, name, color) in enumerate(DEFAULT_STAGES, start=1):
        conn.execute(
            "INSERT INTO stages (id, name, color, position) VALUES (?, ?, ?, ?)",
            (stage_id, name, color, position),
        )

    companies = [
        ("cmp_nova", "Nova Energia", "5211002003", "biuro@nova.example", "+48 22 101 20 30", "nova.example", "Warszawa"),
        ("cmp_modum", "Modum Logistics", "8993001100", "kontakt@modum.example", "+48 71 441 50 60", "modum.example", "Wroclaw"),
        ("cmp_sky", "Skyline Retail", "6762559921", "hello@skyline.example", "+48 12 630 40 11", "skyline.example", "Krakow"),
    ]
    for company in companies:
        conn.execute(
            """
            INSERT INTO companies (id, name, nip, email, phone, website, city, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*company, now),
        )

    contacts = [
        ("ctc_anna", "Anna", "Kowalska", "anna.kowalska@nova.example", "+48 501 201 330", "cmp_nova", "Dyrektor operacyjna"),
        ("ctc_marek", "Marek", "Lis", "marek.lis@modum.example", "+48 602 410 221", "cmp_modum", "Head of Sales"),
        ("ctc_ewa", "Ewa", "Zalewska", "ewa.zalewska@skyline.example", "+48 511 109 908", "cmp_sky", "CEO"),
    ]
    for contact in contacts:
        conn.execute(
            """
            INSERT INTO contacts (id, first_name, last_name, email, phone, company_id, position, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*contact, now),
        )

    close_dates = [
        (datetime.now(timezone.utc) + timedelta(days=7)).date().isoformat(),
        (datetime.now(timezone.utc) + timedelta(days=16)).date().isoformat(),
        (datetime.now(timezone.utc) + timedelta(days=31)).date().isoformat(),
        (datetime.now(timezone.utc) + timedelta(days=45)).date().isoformat(),
    ]
    deals = [
        ("deal_audit", "Audyt procesu sprzedazy", "cmp_nova", "ctc_anna", "new", 14500, 25, "WWW", "Kasia", close_dates[0], 1),
        ("deal_portal", "Portal klienta B2B", "cmp_modum", "ctc_marek", "qualified", 58000, 45, "Polecenie", "Michal", close_dates[1], 1),
        ("deal_migration", "Migracja CRM i automatyzacje", "cmp_sky", "ctc_ewa", "offer", 82000, 65, "LinkedIn", "Kasia", close_dates[2], 1),
        ("deal_support", "Umowa wsparcia premium", "cmp_nova", "ctc_anna", "negotiation", 36000, 80, "Dosprzedaz", "Michal", close_dates[3], 1),
    ]
    for deal in deals:
        conn.execute(
            """
            INSERT INTO deals (
                id, title, company_id, contact_id, stage_id, value, probability, source,
                owner, expected_close, sort_order, currency, description, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PLN', '', ?, ?)
            """,
            (*deal, now, now),
        )

    tasks = [
        ("task_1", "Zadzwonic po decyzje zakupowa", "deal_support", "ctc_anna", close_dates[0], "open", "high", "Michal"),
        ("task_2", "Przygotowac finalna oferte", "deal_migration", "ctc_ewa", close_dates[1], "open", "normal", "Kasia"),
        ("task_3", "Wyslac podsumowanie warsztatu", "deal_portal", "ctc_marek", close_dates[0], "done", "normal", "Michal"),
    ]
    for task in tasks:
        conn.execute(
            """
            INSERT INTO tasks (id, title, deal_id, contact_id, due_date, status, priority, owner, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*task, now, now),
        )

    log_activity(conn, "system", "seed", "Utworzono demo CRM", "Startowe dane zostaly dodane")


def log_activity(conn: sqlite3.Connection, entity_type: str, entity_id: str, action: str, details: str | None = None) -> None:
    conn.execute(
        """
        INSERT INTO activities (id, entity_type, entity_id, action, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (public_id("act"), entity_type, entity_id, action, details, utcnow()),
    )


def require(payload: dict[str, Any], *fields: str) -> None:
    missing = [field for field in fields if not str(payload.get(field, "")).strip()]
    if missing:
        raise ValueError(f"Brak wymaganych pol: {', '.join(missing)}")


def number(value: Any, default: float = 0) -> float:
    if value in (None, ""):
        return default
    return float(value)


def integer(value: Any, default: int = 0) -> int:
    if value in (None, ""):
        return default
    return int(value)


def get_state() -> dict[str, Any]:
    with open_db() as conn:
        stages = [row_to_dict(row) for row in conn.execute("SELECT * FROM stages ORDER BY position")]
        companies = [
            row_to_dict(row)
            for row in conn.execute("SELECT * FROM companies ORDER BY name COLLATE NOCASE")
        ]
        contacts = [
            row_to_dict(row)
            for row in conn.execute(
                """
                SELECT contacts.*, companies.name AS company_name
                FROM contacts
                LEFT JOIN companies ON companies.id = contacts.company_id
                ORDER BY contacts.last_name COLLATE NOCASE, contacts.first_name COLLATE NOCASE
                """
            )
        ]
        deals = [
            row_to_dict(row)
            for row in conn.execute(
                """
                SELECT
                    deals.*,
                    companies.name AS company_name,
                    contacts.first_name || ' ' || contacts.last_name AS contact_name,
                    stages.name AS stage_name,
                    stages.color AS stage_color,
                    COALESCE(open_tasks.open_count, 0) AS open_tasks
                FROM deals
                LEFT JOIN companies ON companies.id = deals.company_id
                LEFT JOIN contacts ON contacts.id = deals.contact_id
                LEFT JOIN stages ON stages.id = deals.stage_id
                LEFT JOIN (
                    SELECT deal_id, COUNT(*) AS open_count
                    FROM tasks
                    WHERE status != 'done'
                    GROUP BY deal_id
                ) open_tasks ON open_tasks.deal_id = deals.id
                ORDER BY stages.position, deals.sort_order, deals.updated_at DESC
                """
            )
        ]
        tasks = [
            row_to_dict(row)
            for row in conn.execute(
                """
                SELECT
                    tasks.*,
                    deals.title AS deal_title,
                    contacts.first_name || ' ' || contacts.last_name AS contact_name
                FROM tasks
                LEFT JOIN deals ON deals.id = tasks.deal_id
                LEFT JOIN contacts ON contacts.id = tasks.contact_id
                ORDER BY
                    CASE tasks.status WHEN 'open' THEN 0 ELSE 1 END,
                    COALESCE(tasks.due_date, '9999-12-31'),
                    tasks.created_at DESC
                """
            )
        ]
        notes = [row_to_dict(row) for row in conn.execute("SELECT * FROM notes ORDER BY created_at DESC")]
        activities = [
            row_to_dict(row)
            for row in conn.execute("SELECT * FROM activities ORDER BY created_at DESC LIMIT 50")
        ]

    pipeline_value = sum(float(deal["value"] or 0) for deal in deals if deal["stage_id"] != "won")
    weighted_value = sum(
        float(deal["value"] or 0) * integer(deal["probability"], 0) / 100
        for deal in deals
        if deal["stage_id"] != "won"
    )
    won_value = sum(float(deal["value"] or 0) for deal in deals if deal["stage_id"] == "won")
    overdue_tasks = sum(1 for task in tasks if task["status"] != "done" and task["due_date"] and task["due_date"] < datetime.now(timezone.utc).date().isoformat())

    return {
        "stages": stages,
        "companies": companies,
        "contacts": contacts,
        "deals": deals,
        "tasks": tasks,
        "notes": notes,
        "activities": activities,
        "stats": {
            "pipeline_value": pipeline_value,
            "weighted_value": weighted_value,
            "won_value": won_value,
            "open_deals": sum(1 for deal in deals if deal["stage_id"] != "won"),
            "open_tasks": sum(1 for task in tasks if task["status"] != "done"),
            "overdue_tasks": overdue_tasks,
        },
    }


def create_deal(payload: dict[str, Any]) -> dict[str, Any]:
    require(payload, "title", "stage_id")
    now = utcnow()
    deal_id = public_id("deal")
    with open_db() as conn:
        max_order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM deals WHERE stage_id = ?",
            (payload["stage_id"],),
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO deals (
                id, title, company_id, contact_id, stage_id, value, currency, probability,
                source, owner, expected_close, description, sort_order, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                deal_id,
                payload["title"].strip(),
                payload.get("company_id") or None,
                payload.get("contact_id") or None,
                payload["stage_id"],
                number(payload.get("value"), 0),
                payload.get("currency") or "PLN",
                integer(payload.get("probability"), 50),
                payload.get("source") or "",
                payload.get("owner") or "Handlowiec",
                payload.get("expected_close") or None,
                payload.get("description") or "",
                max_order + 1,
                now,
                now,
            ),
        )
        log_activity(conn, "deal", deal_id, "Dodano deal", payload["title"].strip())
    return {"id": deal_id}


def update_deal(deal_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "title",
        "company_id",
        "contact_id",
        "stage_id",
        "value",
        "currency",
        "probability",
        "source",
        "owner",
        "expected_close",
        "description",
        "sort_order",
    }
    updates = {key: payload[key] for key in allowed if key in payload}
    if not updates:
        return {"id": deal_id}
    if "value" in updates:
        updates["value"] = number(updates["value"], 0)
    if "probability" in updates:
        updates["probability"] = integer(updates["probability"], 0)
    if "sort_order" in updates:
        updates["sort_order"] = integer(updates["sort_order"], 0)
    for nullable in ("company_id", "contact_id", "expected_close"):
        if updates.get(nullable) == "":
            updates[nullable] = None
    updates["updated_at"] = utcnow()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    with open_db() as conn:
        cur = conn.execute(
            f"UPDATE deals SET {assignments} WHERE id = ?",
            (*updates.values(), deal_id),
        )
        if cur.rowcount == 0:
            raise KeyError("Deal nie istnieje")
        log_activity(conn, "deal", deal_id, "Zaktualizowano deal", ", ".join(updates.keys()))
    return {"id": deal_id}


def delete_entity(table: str, entity_type: str, entity_id: str) -> dict[str, Any]:
    with open_db() as conn:
        cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (entity_id,))
        if cur.rowcount == 0:
            raise KeyError("Rekord nie istnieje")
        log_activity(conn, entity_type, entity_id, "Usunieto rekord", table)
    return {"id": entity_id}


def create_company(payload: dict[str, Any]) -> dict[str, Any]:
    require(payload, "name")
    company_id = public_id("cmp")
    with open_db() as conn:
        conn.execute(
            """
            INSERT INTO companies (id, name, nip, email, phone, website, city, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                company_id,
                payload["name"].strip(),
                payload.get("nip") or "",
                payload.get("email") or "",
                payload.get("phone") or "",
                payload.get("website") or "",
                payload.get("city") or "",
                utcnow(),
            ),
        )
        log_activity(conn, "company", company_id, "Dodano firme", payload["name"].strip())
    return {"id": company_id}


def update_simple(table: str, entity_type: str, entity_id: str, payload: dict[str, Any], allowed: set[str]) -> dict[str, Any]:
    updates = {key: payload[key] for key in allowed if key in payload}
    if not updates:
        return {"id": entity_id}
    assignments = ", ".join(f"{key} = ?" for key in updates)
    with open_db() as conn:
        cur = conn.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", (*updates.values(), entity_id))
        if cur.rowcount == 0:
            raise KeyError("Rekord nie istnieje")
        log_activity(conn, entity_type, entity_id, "Zaktualizowano rekord", ", ".join(updates.keys()))
    return {"id": entity_id}


def create_contact(payload: dict[str, Any]) -> dict[str, Any]:
    require(payload, "first_name", "last_name")
    contact_id = public_id("ctc")
    with open_db() as conn:
        conn.execute(
            """
            INSERT INTO contacts (id, first_name, last_name, email, phone, company_id, position, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                contact_id,
                payload["first_name"].strip(),
                payload["last_name"].strip(),
                payload.get("email") or "",
                payload.get("phone") or "",
                payload.get("company_id") or None,
                payload.get("position") or "",
                utcnow(),
            ),
        )
        log_activity(conn, "contact", contact_id, "Dodano kontakt", f"{payload['first_name']} {payload['last_name']}")
    return {"id": contact_id}


def create_task(payload: dict[str, Any]) -> dict[str, Any]:
    require(payload, "title")
    now = utcnow()
    task_id = public_id("task")
    with open_db() as conn:
        conn.execute(
            """
            INSERT INTO tasks (id, deal_id, contact_id, title, due_date, status, priority, owner, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                payload.get("deal_id") or None,
                payload.get("contact_id") or None,
                payload["title"].strip(),
                payload.get("due_date") or None,
                payload.get("status") or "open",
                payload.get("priority") or "normal",
                payload.get("owner") or "Handlowiec",
                now,
                now,
            ),
        )
        log_activity(conn, "task", task_id, "Dodano zadanie", payload["title"].strip())
    return {"id": task_id}


def update_task(task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    payload["updated_at"] = utcnow()
    return update_simple(
        "tasks",
        "task",
        task_id,
        payload,
        {"deal_id", "contact_id", "title", "due_date", "status", "priority", "owner", "updated_at"},
    )


def create_note(payload: dict[str, Any]) -> dict[str, Any]:
    require(payload, "deal_id", "body")
    note_id = public_id("note")
    with open_db() as conn:
        conn.execute(
            "INSERT INTO notes (id, deal_id, body, author, created_at) VALUES (?, ?, ?, ?, ?)",
            (note_id, payload["deal_id"], payload["body"].strip(), payload.get("author") or "Handlowiec", utcnow()),
        )
        log_activity(conn, "deal", payload["deal_id"], "Dodano notatke", payload["body"].strip()[:160])
    return {"id": note_id}


def render_index() -> str:
    return (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")


class CRMHandler(BaseHTTPRequestHandler):
    server_version = "CRMServer/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/crm", "/crm/deal/kanban"):
            self.send_text(render_index(), "text/html; charset=utf-8")
            return
        if parsed.path == "/api/state":
            self.send_json(get_state())
            return
        if parsed.path == "/healthz":
            self.send_json({"ok": True, "time": utcnow()})
            return
        if parsed.path.startswith("/static/"):
            self.send_static(parsed.path.removeprefix("/static/"))
            return
        self.send_error_json(HTTPStatus.NOT_FOUND, "Nie znaleziono")

    def do_POST(self) -> None:
        self.handle_write("POST")

    def do_PATCH(self) -> None:
        self.handle_write("PATCH")

    def do_DELETE(self) -> None:
        self.handle_write("DELETE")

    def handle_write(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.strip("/").split("/")
        try:
            payload = self.read_json() if method in {"POST", "PATCH"} else {}
            result: dict[str, Any]

            if method == "POST" and parsed.path == "/api/deals":
                result = create_deal(payload)
            elif method == "POST" and parsed.path == "/api/companies":
                result = create_company(payload)
            elif method == "POST" and parsed.path == "/api/contacts":
                result = create_contact(payload)
            elif method == "POST" and parsed.path == "/api/tasks":
                result = create_task(payload)
            elif method == "POST" and parsed.path == "/api/notes":
                result = create_note(payload)
            elif method == "PATCH" and len(path) == 3 and path[:2] == ["api", "deals"]:
                result = update_deal(path[2], payload)
            elif method == "PATCH" and len(path) == 3 and path[:2] == ["api", "companies"]:
                result = update_simple("companies", "company", path[2], payload, {"name", "nip", "email", "phone", "website", "city"})
            elif method == "PATCH" and len(path) == 3 and path[:2] == ["api", "contacts"]:
                result = update_simple("contacts", "contact", path[2], payload, {"first_name", "last_name", "email", "phone", "company_id", "position"})
            elif method == "PATCH" and len(path) == 3 and path[:2] == ["api", "tasks"]:
                result = update_task(path[2], payload)
            elif method == "DELETE" and len(path) == 3 and path[:2] == ["api", "deals"]:
                result = delete_entity("deals", "deal", path[2])
            elif method == "DELETE" and len(path) == 3 and path[:2] == ["api", "companies"]:
                result = delete_entity("companies", "company", path[2])
            elif method == "DELETE" and len(path) == 3 and path[:2] == ["api", "contacts"]:
                result = delete_entity("contacts", "contact", path[2])
            elif method == "DELETE" and len(path) == 3 and path[:2] == ["api", "tasks"]:
                result = delete_entity("tasks", "task", path[2])
            else:
                self.send_error_json(HTTPStatus.NOT_FOUND, "Nie znaleziono")
                return

            self.send_json({"ok": True, **result})
        except ValueError as exc:
            self.send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except sqlite3.IntegrityError as exc:
            self.send_error_json(HTTPStatus.BAD_REQUEST, f"Blad danych: {exc}")
        except KeyError as exc:
            self.send_error_json(HTTPStatus.NOT_FOUND, str(exc).strip("'"))
        except Exception as exc:
            self.send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, f"Blad serwera: {exc}")

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        if not raw:
            return {}
        content_type = self.headers.get("Content-Type", "")
        if "application/x-www-form-urlencoded" in content_type:
            return {key: values[-1] for key, values in parse_qs(raw).items()}
        return json.loads(raw)

    def send_static(self, name: str) -> None:
        safe_name = Path(name).name
        file_path = STATIC_DIR / safe_name
        if not file_path.exists():
            self.send_error_json(HTTPStatus.NOT_FOUND, "Nie znaleziono pliku")
            return
        content_type = "text/plain"
        if file_path.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif file_path.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        self.send_text(file_path.read_text(encoding="utf-8"), content_type)

    def send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_text(self, text: str, content_type: str) -> None:
        body = text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status: HTTPStatus, message: str) -> None:
        self.send_json({"ok": False, "error": message}, status)

    def log_message(self, format: str, *args: Any) -> None:
        if os.getenv("CRM_ACCESS_LOG", "0") == "1":
            super().log_message(format, *args)


def make_server(host: str, port: int) -> ThreadingHTTPServer:
    init_db(seed=True)
    return ThreadingHTTPServer((host, port), CRMHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serwerowy CRM kanban")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    args = parser.parse_args()
    server = make_server(args.host, args.port)
    print(f"CRM dziala na http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nZamykanie CRM")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
