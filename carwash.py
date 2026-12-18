# -*- coding: utf-8 -*-
"""
Информационная система для автомойки «АвтоМойка» (мойка самообслуживания).

Курсовой проект по МДК 05.01 «Проектирование и дизайн информационных систем».


Стек: Python 3.12 + PyQt6 + PostgreSQL 17 (драйвер psycopg 3).
Запуск: python carwash.py   (или run.bat)

База данных хранится на сервере PostgreSQL. Все терминалы и рабочие места —
на этом же компьютере или на других компьютерах сети — подключаются к одному
серверу и работают с общими данными. Адрес сервера задаётся в словаре BAZA.

Файл состоит из четырёх частей:
    1. База данных  — подключение к серверу, схема таблиц и начальное заполнение;
    2. Расчёты      — стоимость включения, списание материалов, бонусы;
    3. Экраны       — семь экранов по макетам из технического задания;
    4. Главное окно — шапка с переключателем роли.
Оформление (цвета и стили) вынесено в отдельный файл ui.py.

Экраны (1–7 соответствуют рисункам 4–10 ТЗ):
    1. Терминал: выбор бокса          — EkranKlienta, первая страница
    2. Терминал: мойка                — EkranKlienta, вторая страница
    3. Терминал: итог мойки           — EkranKlienta, третья страница
    4. Вход сотрудника                — OknoVhoda
    5. Менеджер                       — EkranMenedzhera
    6. Владелец: отчёт                — EkranVladelca, вкладка «Отчёт»
    7. Владелец: тарифы и нормы       — EkranVladelca, вкладка «Тарифы и нормы»
Других окон в программе нет: ошибки выводятся надписью на самом экране.

Начальные пароли сотрудников задаются переменными среды (см. README.md).
"""

import hashlib
import os
import re
import time
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import socket
import sys
from datetime import datetime, timedelta

import psycopg
from psycopg.rows import dict_row
from psycopg import sql

from PyQt6.QtCore import Qt, QTimer, QDate, QLocale, QPoint
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QDialog,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QButtonGroup,
    QPushButton,
    QLineEdit,
    QSizePolicy,
    QFrame,
    QMenu,
    QDateEdit,
    QDoubleSpinBox,
)

import ui

# Сервер PostgreSQL. На других компьютерах сети вместо localhost пишется адрес сервера.
BAZA = {
    "host": os.getenv("CARWASH_HOST", "localhost"),
    "port": os.getenv("CARWASH_PORT", "5432"),
    "dbname": os.getenv("CARWASH_DB", "carwash"),
    "user": os.getenv("CARWASH_USER", "postgres"),
    "password": os.getenv("CARWASH_PASSWORD", ""),
    "connect_timeout": 4,
}
KOMPYUTER = socket.gethostname()  # имя этого компьютера — им помечаются его мойки

PROCENT_BONUSA = 5  # процент от потраченного, который уходит в бонусы
SUMMY_OPLAT = (100, 200, 500, 1000)  # кнопки пополнения на терминале, руб.

# NUMERIC из PostgreSQL остаётся Decimal и в Python.
KOPEYKA = Decimal("0.01")
BLOK_SEANSA = 170501  # блокировка на время жизни терминала
BLOK_SMENY = 170502  # синхронизация открытия и закрытия смены


def okruglit(znachenie):
    return Decimal(str(znachenie)).quantize(KOPEYKA, rounding=ROUND_HALF_UP)


def blokirovat_smeny(svyaz):
    svyaz.execute("SELECT pg_advisory_xact_lock(%s, 0)", (BLOK_SMENY,))


# =============================================================================
#  1. База данных
# =============================================================================
def hesh_parolya(tekst):
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()


def podklyuchitsya():
    """Подключение к серверу. autocommit: одиночный запрос сохраняется сразу,
    а операции из нескольких запросов оборачиваются в with con.transaction()."""
    return psycopg.connect(**BAZA, row_factory=dict_row, autocommit=True)


SHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    id       SERIAL PRIMARY KEY,
    fio      TEXT   NOT NULL,
    login    TEXT   NOT NULL UNIQUE,
    pwd_hash TEXT   NOT NULL,
    role     TEXT   NOT NULL CHECK (role IN ('manager', 'owner'))
);

CREATE TABLE IF NOT EXISTS clients (
    id       SERIAL PRIMARY KEY,
    phone    TEXT          NOT NULL UNIQUE,
    bonus    NUMERIC(16,2) NOT NULL DEFAULT 0 CHECK (bonus >= 0),
    reg_date TIMESTAMP(0)  NOT NULL
);

CREATE TABLE IF NOT EXISTS boxes (
    id     SERIAL PRIMARY KEY,
    number INTEGER NOT NULL UNIQUE,
    state  TEXT    NOT NULL DEFAULT 'free'
                   CHECK (state IN ('free', 'busy', 'service'))
);

-- Материал: химия учитывается на складе (is_stock = true),
-- вода и электроэнергия — только для расчёта себестоимости (is_stock = false).
CREATE TABLE IF NOT EXISTS materials (
    id        SERIAL PRIMARY KEY,
    name      TEXT          NOT NULL UNIQUE,
    unit      TEXT          NOT NULL,
    price     NUMERIC(10,2) NOT NULL CHECK (price >= 0),
    stock     NUMERIC(12,2) NOT NULL DEFAULT 0,
    min_stock NUMERIC(12,2) NOT NULL DEFAULT 0,
    is_stock  BOOLEAN       NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS programs (
    id     SERIAL PRIMARY KEY,
    name   TEXT          NOT NULL UNIQUE,
    tariff NUMERIC(10,2) NOT NULL CHECK (tariff > 0)    -- рублей за минуту
);

CREATE TABLE IF NOT EXISTS norms (
    id          SERIAL PRIMARY KEY,
    program_id  INTEGER       NOT NULL REFERENCES programs(id),
    material_id INTEGER       NOT NULL REFERENCES materials(id),
    per_minute  NUMERIC(10,3) NOT NULL CHECK (per_minute > 0),
    UNIQUE (program_id, material_id)
);

CREATE TABLE IF NOT EXISTS shifts (
    id          SERIAL PRIMARY KEY,
    employee_id INTEGER       NOT NULL REFERENCES employees(id),
    opened      TIMESTAMP(0)  NOT NULL,
    closed      TIMESTAMP(0),
    cash_out    NUMERIC(16,2) NOT NULL DEFAULT 0 CHECK (cash_out >= 0)      -- наличные, сданные при закрытии
);

CREATE TABLE IF NOT EXISTS sessions (
    id         SERIAL PRIMARY KEY,
    box_id     INTEGER       NOT NULL REFERENCES boxes(id),
    client_id  INTEGER                REFERENCES clients(id),
    shift_id   INTEGER NOT NULL REFERENCES shifts(id),
    computer   TEXT          NOT NULL,             -- компьютер, на котором идёт мойка
    started    TIMESTAMP(0)  NOT NULL,
    finished   TIMESTAMP(0),
    rest_bonus NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (rest_bonus >= 0)
);

CREATE TABLE IF NOT EXISTS payments (
    id         SERIAL PRIMARY KEY,
    session_id INTEGER       NOT NULL REFERENCES sessions(id),
    kind       TEXT          NOT NULL CHECK (kind IN ('cash', 'card', 'bonus')),
    amount     NUMERIC(10,2) NOT NULL CHECK (amount > 0),
    moment     TIMESTAMP(0)  NOT NULL
);

CREATE TABLE IF NOT EXISTS activations (
    id         SERIAL PRIMARY KEY,
    session_id INTEGER       NOT NULL REFERENCES sessions(id),
    program_id INTEGER       NOT NULL REFERENCES programs(id),
    started    TIMESTAMP(0)  NOT NULL,
    seconds    INTEGER       NOT NULL CHECK (seconds > 0),
    tariff     NUMERIC(10,2) NOT NULL CHECK (tariff > 0)
);

CREATE TABLE IF NOT EXISTS writeoffs (
    id            SERIAL PRIMARY KEY,
    activation_id INTEGER       NOT NULL REFERENCES activations(id),
    material_id   INTEGER       NOT NULL REFERENCES materials(id),
    qty           NUMERIC(12,2) NOT NULL CHECK (qty > 0),
    amount        NUMERIC(18,2) NOT NULL CHECK (amount >= 0),
    UNIQUE (activation_id, material_id)
);

CREATE TABLE IF NOT EXISTS receipts (
    id          SERIAL PRIMARY KEY,
    material_id INTEGER       NOT NULL REFERENCES materials(id),
    qty         NUMERIC(12,2) NOT NULL CHECK (qty > 0),
    price       NUMERIC(10,2) NOT NULL CHECK (price >= 0),
    moment      TIMESTAMP(0)  NOT NULL,
    employee_id INTEGER NOT NULL REFERENCES employees(id)
);

CREATE INDEX IF NOT EXISTS ix_sessions_shift ON sessions(shift_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_sessions_live ON sessions(box_id) WHERE finished IS NULL;
CREATE INDEX IF NOT EXISTS ix_sessions_started ON sessions(started);
CREATE INDEX IF NOT EXISTS ix_payments_session ON payments(session_id);
CREATE INDEX IF NOT EXISTS ix_activations_started ON activations(started);
CREATE INDEX IF NOT EXISTS ix_activations_session ON activations(session_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_open_shift ON shifts((1)) WHERE closed IS NULL;

-- Итоги зависят только от фактов на момент операции. Изменения справочников
-- не меняют старые чеки. Денежные суммы округляются один раз по каждой услуге.
CREATE OR REPLACE VIEW activation_details AS
SELECT a.*,
       a.started + a.seconds * interval '1 second' AS finished,
       ROUND(a.tariff * a.seconds / 60, 2) AS price,
       COALESCE((SELECT SUM(w.amount) FROM writeoffs w
                 WHERE w.activation_id = a.id), 0.00) AS cost
FROM activations a;

-- Независимые суммы позволяют избежать умножения строк при нескольких
-- пополнениях и нескольких запусках в одной сессии.
CREATE OR REPLACE VIEW session_totals AS
SELECT s.*,
       CASE WHEN s.finished IS NULL THEN 'active' ELSE 'closed' END AS status,
       COALESCE((SELECT SUM(p.amount) FROM payments p
                 WHERE p.session_id = s.id), 0.00) AS paid_in,
       COALESCE((SELECT SUM(a.price) FROM activation_details a
                 WHERE a.session_id = s.id), 0.00) AS spent,
       COALESCE((SELECT SUM(a.cost) FROM activation_details a
                 WHERE a.session_id = s.id), 0.00) AS cost
FROM sessions s;
"""

MATERIALY = [
    # название, ед., цена закупки, остаток, мин. остаток, складской
    ("Вода техническая", "л", 0.04, 0, 0, False),
    ("Вода осмоса", "л", 0.15, 0, 0, False),
    ("Электроэнергия", "кВт·ч", 8.00, 0, 0, False),
    ("Шампунь для пены", "мл", 0.45, 20000, 4000, True),
    ("Воск защитный", "мл", 0.70, 6000, 1500, True),
    ("Средство для дисков", "мл", 0.50, 5000, 1200, True),
    ("Чернитель резины", "мл", 0.60, 3000, 800, True),
]

# программа: тариф, {материал: расход в минуту}
PROGRAMMY = [
    ("Предварительная мойка", 14.0, {"Вода техническая": 9, "Электроэнергия": 0.08}),
    ("Активная пена", 18.0, {"Вода техническая": 8, "Шампунь для пены": 8, "Электроэнергия": 0.08}),
    ("Мойка щёткой", 16.0, {"Вода техническая": 8, "Шампунь для пены": 6, "Электроэнергия": 0.06}),
    ("Ополаскивание", 14.0, {"Вода техническая": 9, "Электроэнергия": 0.08}),
    ("Мойка дисков", 17.0, {"Вода техническая": 8, "Средство для дисков": 6, "Электроэнергия": 0.08}),
    ("Воск", 20.0, {"Вода техническая": 7, "Воск защитный": 5, "Электроэнергия": 0.08}),
    ("Осмос", 22.0, {"Вода осмоса": 6, "Электроэнергия": 0.10}),
    ("Чернение резины", 18.0, {"Чернитель резины": 8, "Электроэнергия": 0.02}),
    ("Пылесос", 10.0, {"Электроэнергия": 0.03}),
    ("Обдув воздухом", 10.0, {"Электроэнергия": 0.04}),
]


def sozdat_bazu():
    """Создать базу на сервере и наполнить её начальными данными при первом запуске."""
    # Базу создаём через служебную базу postgres — она есть на любом сервере.
    with psycopg.connect(**{**BAZA, "dbname": "postgres"}, autocommit=True) as administrator:
        administrator.execute("SELECT pg_advisory_lock(%s, 1)", (BLOK_SMENY,))
        if not administrator.execute("SELECT 1 FROM pg_database WHERE datname=%s", (BAZA["dbname"],)).fetchone():
            administrator.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8'").format(sql.Identifier(BAZA["dbname"])))

    svyaz = podklyuchitsya()
    with svyaz.transaction():
        blokirovat_smeny(svyaz)
        svyaz.execute(SHEMA)

        if not svyaz.execute("SELECT 1 FROM employees").fetchone():
            for zapis in [
                ("Иванов И. И.", "manager", hesh_parolya(os.environ["CARWASH_MANAGER_PASSWORD"]), "manager"),
                ("Петров П. П.", "owner", hesh_parolya(os.environ["CARWASH_OWNER_PASSWORD"]), "owner"),
            ]:
                svyaz.execute("INSERT INTO employees (fio, login, pwd_hash, role) VALUES (%s,%s,%s,%s)", zapis)

        if not svyaz.execute("SELECT 1 FROM boxes").fetchone():
            for i in range(1, 5):
                svyaz.execute("INSERT INTO boxes (number) VALUES (%s)", (i,))

        if not svyaz.execute("SELECT 1 FROM materials").fetchone():
            for zapis in MATERIALY:
                svyaz.execute(
                    "INSERT INTO materials (name, unit, price, stock, min_stock, is_stock) VALUES (%s,%s,%s,%s,%s,%s)",
                    zapis,
                )

        if not svyaz.execute("SELECT 1 FROM programs").fetchone():
            kody_materialov = {zapis["name"]: zapis["id"] for zapis in svyaz.execute("SELECT id, name FROM materials")}
            for imya, tarif, normy in PROGRAMMY:
                kod_programmy = svyaz.execute(
                    "INSERT INTO programs (name, tariff) VALUES (%s,%s) RETURNING id", (imya, tarif)
                ).fetchone()["id"]
                for nazvanie_materiala, norma in normy.items():
                    svyaz.execute(
                        "INSERT INTO norms (program_id, material_id, per_minute) VALUES (%s,%s,%s)",
                        (kod_programmy, kody_materialov[nazvanie_materiala], norma),
                    )
    svyaz.close()


# =============================================================================
#  2. Расчёты
# =============================================================================
def rubli(znachenie):
    """1234.5 -> «1 234,50 руб.»: пробел разделяет тысячи, запятая — дробную часть."""
    return f"{znachenie:,.2f}".replace(",", " ").replace(".", ",") + " руб."


def chislo(znachenie):
    """Число с запятой: 0.08 -> «0,08», 8.0 -> «8»."""
    return format(Decimal(str(znachenie)).normalize(), "f").replace(".", ",")


def seychas():
    return datetime.now().replace(microsecond=0)


def vremya(sekundy):
    return str(timedelta(seconds=int(sekundy)))


def vremya_otcheta(sekundy):
    """Время работы в отчёте. Для целых минут секунды не выводятся."""
    chasy, ostatok = divmod(sekundy, 3600)
    minuty, sekundy = divmod(ostatok, 60)
    if not sekundy:
        return f"{chasy} ч {minuty:02} мин"
    if chasy:
        return f"{chasy}:{minuty:02}:{sekundy:02}"
    if minuty:
        return f"{minuty} мин {sekundy} с"
    return f"{sekundy} с"


def balans_seansa(svyaz, kod_seansa):
    zapis = svyaz.execute("SELECT paid_in, spent FROM session_totals WHERE id=%s", (kod_seansa,)).fetchone()
    return zapis["paid_in"] - zapis["spent"]


def limit_sekund(balans, tarif):
    """Только целые оплаченные секунды, без погрешности float."""
    return max(0, int(Decimal(str(balans)) * 60 // Decimal(str(tarif))))


def okruglit_rashod(kolichestvo, edinica):
    kolichestvo = Decimal(str(kolichestvo))
    return kolichestvo.to_integral_value(rounding=ROUND_CEILING) if edinica == "мл" else okruglit(kolichestvo)


def rashod_materiala(zapis, sekundy):
    kolichestvo = okruglit_rashod(zapis["per_minute"] * sekundy / 60, zapis["unit"])
    return kolichestvo, okruglit(kolichestvo * zapis["price"])


def zatraty_za_minutu(svyaz, kod_programmy):
    stroki = svyaz.execute(
        "SELECT n.per_minute, m.price, m.unit FROM norms n "
        "JOIN materials m ON m.id=n.material_id WHERE n.program_id=%s",
        (kod_programmy,),
    )
    return sum((rashod_materiala(zapis, 60)[1] for zapis in stroki), Decimal(0))


def proshlo_sekund(vklyuchenie):
    # Отсчёт не зависит от перевода часов. Лишнее время при задержке таймера не оплачивается.
    proshlo = int(time.monotonic() - vklyuchenie["clock"])
    return min(vklyuchenie["max_sec"], max(0, proshlo))


def plata(vklyuchenie, sekundy):
    return okruglit(vklyuchenie["tariff"] * sekundy / 60)


def blokirovat_seans(svyaz, kod_seansa):
    """Сначала блокируем сессию, затем читаем итоги с учётом последней операции."""
    zapis = svyaz.execute("SELECT id FROM sessions WHERE id=%s FOR UPDATE", (kod_seansa,)).fetchone()
    if zapis:
        return svyaz.execute(
            "SELECT id, box_id, client_id, finished, paid_in, spent, rest_bonus FROM session_totals WHERE id=%s",
            (kod_seansa,),
        ).fetchone()


def zapisat_vklyuchenie(svyaz, vklyuchenie, *, sekundy=None):
    """Включение и его списания проводятся одной транзакцией."""
    # При переключении используется та же отметка времени, что и при проверке остатка.
    if sekundy is None:
        sekundy = proshlo_sekund(vklyuchenie)
    if sekundy < 1:
        return
    cena = plata(vklyuchenie, sekundy)
    with svyaz.transaction():
        seans = blokirovat_seans(svyaz, vklyuchenie["session_id"])
        if not seans or seans["finished"] is not None or cena > seans["paid_in"] - seans["spent"]:
            return
        kod_vklyucheniya = svyaz.execute(
            "INSERT INTO activations (session_id, program_id, started, seconds, tariff) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (
                vklyuchenie["session_id"],
                vklyuchenie["program_id"],
                vklyuchenie["started"],
                sekundy,
                vklyuchenie["tariff"],
            ),
        ).fetchone()["id"]

        stroki = svyaz.execute(
            "SELECT n.per_minute, m.id AS mid, m.unit, m.price, m.is_stock FROM norms n "
            "JOIN materials m ON m.id=n.material_id WHERE n.program_id=%s ORDER BY m.id",
            (vklyuchenie["program_id"],),
        ).fetchall()
        for zapis in stroki:
            kolichestvo, summa = rashod_materiala(zapis, sekundy)
            # У коротких включений расход энергии может округлиться до 0,00.
            if not kolichestvo:
                continue
            svyaz.execute(
                "INSERT INTO writeoffs (activation_id, material_id, qty, amount) VALUES (%s,%s,%s,%s)",
                (kod_vklyucheniya, zapis["mid"], kolichestvo, summa),
            )
            if zapis["is_stock"]:
                svyaz.execute("UPDATE materials SET stock=stock-%s WHERE id=%s", (kolichestvo, zapis["mid"]))


def summa_bonusa(potracheno, ostatok):
    return okruglit(Decimal(str(ostatok)) + Decimal(str(potracheno)) * PROCENT_BONUSA / 100)


def nayti_klienta(svyaz, cifry):
    zapis = svyaz.execute(
        "INSERT INTO clients (phone, bonus, reg_date) VALUES (%s,0,%s) ON CONFLICT (phone) DO NOTHING RETURNING id",
        (cifry, seychas()),
    ).fetchone()
    if not zapis:
        zapis = svyaz.execute("SELECT id FROM clients WHERE phone=%s", (cifry,)).fetchone()
    return zapis["id"]


def zakryt_seans(svyaz, kod_seansa):
    """Закрыть сессию: остаток и процент от потраченного — в бонусы, без телефона сгорает."""
    with svyaz.transaction():
        seans = blokirovat_seans(svyaz, kod_seansa)
        if seans["finished"] is not None:
            return seans["spent"], seans["rest_bonus"]
        ostatok = seans["paid_in"] - seans["spent"]
        k_nachisleniyu = Decimal(0)
        if seans["client_id"]:
            k_nachisleniyu = summa_bonusa(seans["spent"], ostatok)
            svyaz.execute("UPDATE clients SET bonus = bonus + %s WHERE id=%s", (k_nachisleniyu, seans["client_id"]))
        svyaz.execute(
            "UPDATE sessions SET finished=%s, rest_bonus=%s WHERE id=%s", (seychas(), k_nachisleniyu, kod_seansa)
        )
        svyaz.execute("UPDATE boxes SET state='free' WHERE id=%s", (seans["box_id"],))
    return seans["spent"], k_nachisleniyu


def zakryt_prervannye_seansy(svyaz):
    """Мойки этого компьютера, оставшиеся незакрытыми после сбоя, закрываются при запуске.

    Программа держит текущую мойку в памяти экрана клиента. Если программа упала
    посреди мойки, в базе сессия осталась бы «active», а бокс — «busy» навсегда.
    Чужие мойки не трогаем: на других компьютерах сети они идут прямо сейчас.
    """
    with svyaz.transaction():
        stroki = svyaz.execute(
            "SELECT id FROM sessions WHERE finished IS NULL AND computer=%s", (KOMPYUTER,)
        ).fetchall()
        for zapis in stroki:
            # Другой экземпляр программы на этом же ПК может ещё обслуживать клиента.
            svoboden = svyaz.execute(
                "SELECT pg_try_advisory_xact_lock(%s,%s) AS ok", (BLOK_SEANSA, zapis["id"])
            ).fetchone()["ok"]
            if svoboden:
                zakryt_seans(svyaz, zapis["id"])


def tekushchaya_smena(svyaz):
    return svyaz.execute("SELECT * FROM shifts WHERE closed IS NULL ORDER BY id DESC LIMIT 1").fetchone()


def poluchit_smenu(svyaz):
    """Вернуть номер открытой смены. При первой мойке открыть смену автоматически."""
    smena = tekushchaya_smena(svyaz)
    if smena:
        return smena["id"]

    menedzher = svyaz.execute("SELECT id FROM employees WHERE role='manager' ORDER BY id LIMIT 1").fetchone()
    smena = svyaz.execute(
        "INSERT INTO shifts (employee_id, opened) VALUES (%s,%s) RETURNING id",
        (menedzher["id"], seychas()),
    ).fetchone()
    return smena["id"]


def cifry_telefona(tekst):
    """Из «+7 (900) 123-45-67» оставляет «79001234567». Неверный номер — пустая строка."""
    tekst = tekst.strip()
    if not re.fullmatch(r"(?:\+7|[78])[ -]?(?:\([0-9]{3}\)|[0-9]{3})[ -]?[0-9]{3}[ -]?[0-9]{2}[ -]?[0-9]{2}", tekst):
        return ""
    cifry = "".join(znak for znak in tekst if znak.isdigit())
    if len(cifry) == 11 and cifry[0] == "8":
        cifry = "7" + cifry[1:]
    return cifry if len(cifry) == 11 and cifry[0] == "7" else ""


def skryt_telefon(cifry):
    """79001234567 -> «+7 *** ***-45-67»."""
    return f"+7 *** ***-{cifry[7:9]}-{cifry[9:11]}"


# =============================================================================
#  3.1 Экраны 1, 2 и 3 — терминал клиента
# =============================================================================
PODPISI_BOKSOV = {"free": "свободен", "busy": "занят", "service": "обслуживание"}


def obrabotchik(element, deystvie, *argumenty):
    """Перехватываем ошибки PostgreSQL на границе между сигналом Qt и операцией."""

    def vypolnit(*_):
        try:
            deystvie(*argumenty)
        except psycopg.Error:
            okno = element.window()
            if isinstance(okno, GlavnoeOkno):
                okno.oshibka_bazy()
            elif isinstance(element, QDialog):
                element.tekst_oshibki.setText("Нет связи с базой. Закройте окно входа.")
            else:
                # Обработчик вызван до присоединения экрана к главному окну.
                element.setEnabled(False)

    return vypolnit


def knopka_deystviya(ekran, tekst, deystvie, stil="Primary"):
    """Связать кнопку с действием и общей обработкой ошибок базы."""
    knopka = QPushButton(tekst)
    knopka.setObjectName(stil)
    knopka.clicked.connect(obrabotchik(ekran, deystvie))
    return knopka


class EkranKlienta(QWidget):
    """Терминал у бокса. Три страницы: выбор бокса (экран 1), мойка (экран 2)
    и итог мойки (экран 3)."""

    def __init__(self, svyaz, kod_seansa=None):
        super().__init__()
        self.svyaz = svyaz
        self.kod_seansa = kod_seansa  # мойка этого терминала (None — мойки нет)
        self.vklyuchenie = None  # текущее включение программы
        self.itog = False  # True — мойка окончена, показан её итог
        self.posledniy_balans = None
        self.vremya_obnovleniya = 0
        self.knopki_programm = {}  # id программы -> кнопка в списке слева
        self.knopki_boksov = {}  # id бокса -> плитка

        self.stranicy = QStackedWidget()
        self.stranicy.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.stranicy.addWidget(self.ekran_vybora())
        self.stranicy.addWidget(self.ekran_moyki())
        self.stranicy.addWidget(self.ekran_itoga())
        osnova = QVBoxLayout(self)
        osnova.setContentsMargins(28, 24, 28, 24)
        osnova.addWidget(self.stranicy)
        self.stranicy.currentChanged.connect(lambda i: osnova.setContentsMargins(28, 24, 7 if i == 1 else 28, 24))

        self.taymer = QTimer(self)
        self.taymer.timeout.connect(obrabotchik(self, self.po_taymeru))
        self.taymer.start(200)
        self.obnovit()

    def stranica_klienta(self):
        """Общая карточка для выбора бокса и итога мойки."""
        stranica = QWidget()
        obolochka = QHBoxLayout(stranica)
        panel, razmetka_karty = ui.kartochka()
        panel.setFixedWidth(640)
        razmetka_karty.setContentsMargins(30, 26, 30, 26)
        razmetka_karty.setSpacing(0)
        obolochka.addStretch()
        obolochka.addWidget(panel, 0, Qt.AlignmentFlag.AlignVCenter)
        obolochka.addStretch()
        return stranica, razmetka_karty

    def pole_telefona(self, deystvie):
        pole = QLineEdit()
        pole.setObjectName("BigInput")
        pole.setPlaceholderText("+7 900 000-00-00")
        pole.textChanged.connect(obrabotchik(self, deystvie))
        return pole

    # ---------------------------------------------------- экран 1: выбор бокса
    def ekran_vybora(self):
        stranica, razmetka_karty = self.stranica_klienta()
        razmetka_karty.addWidget(ui.nadpis("Выберите бокс", "Big"))

        razmetka_karty.addSpacing(20)
        self.ryad_boksov = QHBoxLayout()
        self.ryad_boksov.setSpacing(12)
        self.ruchnoy_vybor = False
        self.gruppa_boksov = QButtonGroup(self)
        self.gruppa_boksov.buttonClicked.connect(obrabotchik(self, self.vybrat_boks))
        razmetka_karty.addWidget(ui.lenta_boksov(self.ryad_boksov, 68))
        razmetka_karty.addSpacing(20)

        razmetka_karty.addWidget(ui.nadpis("Телефон", "Muted"))
        razmetka_karty.addSpacing(6)
        self.telefon = self.pole_telefona(self.pokazat_bonus)
        razmetka_karty.addWidget(self.telefon)
        self.tekst_bonusa = ui.nadpis("")  # бонусы клиента или «Неверный номер»
        razmetka_karty.addSpacing(10)
        razmetka_karty.addWidget(self.tekst_bonusa)
        razmetka_karty.addSpacing(18)
        self.start_razreshen_s = 0.0
        self.knopka_starta = knopka_deystviya(self, "НАЧАТЬ МОЙКУ", self.nachat_moyku, "StartButton")
        razmetka_karty.addWidget(self.knopka_starta)

        return stranica

    def vybrat_boks(self):
        self.ruchnoy_vybor = True
        self.start_razreshen_s = 0.0
        self.pokazat_bonus()

    def pokazat_bonus(self):
        tekst = self.telefon.text().strip()
        cifry = cifry_telefona(tekst)
        vybran = self.gruppa_boksov.checkedButton()
        dostupen = vybran is not None and vybran.isEnabled()
        # Ввод нового номера или ручной выбор бокса означает намеренный запуск.
        if cifry:
            self.start_razreshen_s = 0.0
        mozhno_nachat = dostupen and (not tekst or bool(cifry))
        self.knopka_starta.setEnabled(mozhno_nachat and time.monotonic() >= self.start_razreshen_s)
        if tekst and not cifry:
            self.tekst_bonusa.setText("Неверный номер")
        elif self.ruchnoy_vybor and not dostupen:
            self.tekst_bonusa.setText("Бокс недоступен. Выберите свободный бокс.")
        elif not tekst:
            self.tekst_bonusa.setText("")
        else:
            klient = self.svyaz.execute("SELECT bonus FROM clients WHERE phone=%s", (cifry,)).fetchone()
            self.tekst_bonusa.setText(f"Бонусы: <b>{rubli(klient['bonus'] if klient else 0)}</b>")

    def nachat_moyku(self):
        if self.kod_seansa is not None:
            return
        kod_boksa = next(
            (kod for kod, knopka in self.knopki_boksov.items() if knopka.isChecked() and knopka.isEnabled()), None
        )
        tekst = self.telefon.text().strip()
        cifry = cifry_telefona(tekst)
        if kod_boksa is None or (tekst and not cifry):
            return

        with self.svyaz.transaction():
            blokirovat_smeny(self.svyaz)
            # Бокс мог только что занять другой терминал (на этом или другом компьютере):
            # UPDATE ... WHERE state='free' пройдёт только у одного из них.
            zanyat = self.svyaz.execute(
                "UPDATE boxes SET state='busy' WHERE id=%s AND state='free'", (kod_boksa,)
            ).rowcount
            if zanyat:
                kod_klienta = nayti_klienta(self.svyaz, cifry) if cifry else None

                kod_smeny = poluchit_smenu(self.svyaz)
                self.kod_seansa = self.svyaz.execute(
                    "INSERT INTO sessions (box_id, client_id, shift_id, computer, started) "
                    "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                    (kod_boksa, kod_klienta, kod_smeny, KOMPYUTER, seychas()),
                ).fetchone()["id"]
                # Сервер сам освобождает блокировку при обрыве соединения.
                self.svyaz.execute("SELECT pg_advisory_lock(%s,%s)", (BLOK_SEANSA, self.kod_seansa))
        if not zanyat:  # бокс уже занят — просто обновляем плитки
            self.obnovit()
            return
        self.ruchnoy_vybor = False
        self.telefon.clear()
        self.oshibka_oplaty.clear()
        self.knopka_nalichnyh.setChecked(True)
        self.obnovit()

    # ---------------------------------------------------------- экран 2: мойка
    def ekran_moyki(self):
        stranica = QWidget()
        osnova = QVBoxLayout(stranica)
        osnova.setContentsMargins(0, 0, 0, 0)
        osnova.setSpacing(16)

        verh = QHBoxLayout()
        self.nomer_boksa = ui.nadpis("", "BoxNumber")
        self.tekst_klienta = ui.nadpis("", "Strong")
        verh.addWidget(self.nomer_boksa)
        verh.addStretch()
        verh.addWidget(self.tekst_klienta)
        verh.addSpacing(15)
        osnova.addLayout(verh)

        razmetka = QHBoxLayout()
        razmetka.setSpacing(18)
        osnova.addLayout(razmetka, 1)

        razmetka.addWidget(self.spisok_programm(), 2)

        sprava = QVBoxLayout()
        sprava.setSpacing(16)
        sprava.addWidget(self.blok_oplaty())
        sprava.addWidget(self.blok_vremeni(), 1)

        knopki = QHBoxLayout()
        knopki.setSpacing(12)
        self.knopka_pauzy = knopka_deystviya(self, "ПАУЗА", self.ostanovit_programmu, "PauseButton")
        zavershit = knopka_deystviya(self, "ЗАВЕРШИТЬ МОЙКУ", self.zavershit_moyku, "FinishButton")
        knopki.addWidget(self.knopka_pauzy, 54)
        knopki.addWidget(zavershit, 100)
        sprava.addLayout(knopki)

        razmetka.addLayout(sprava, 3)
        return stranica

    def spisok_programm(self):
        sleva, levyy_blok = ui.kartochka("Программы")
        sleva.setFixedWidth(380)
        prokrutka = ui.SpisokProgramm()
        prokrutka.setWidgetResizable(True)
        prokrutka.setFrameShape(QFrame.Shape.NoFrame)
        konteyner = QWidget()
        konteyner.setObjectName("ScrollHost")
        self.spisok_knopok = QVBoxLayout(konteyner)
        self.spisok_knopok.setContentsMargins(0, 0, 8, 0)
        self.spisok_knopok.setSpacing(8)
        prokrutka.setWidget(konteyner)
        prokrutka.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        levyy_blok.addWidget(prokrutka, 1)
        return sleva

    def blok_oplaty(self):
        blok_balansa, razmetka = ui.kartochka("Баланс")
        self.tekst_balansa = ui.nadpis("", "Balance")
        self.oshibka_oplaty = ui.nadpis("", None, ui.KRASNYY)
        razmetka.addWidget(ui.ryad(self.tekst_balansa, self.oshibka_oplaty))
        oplata = QGridLayout()
        oplata.setHorizontalSpacing(12)
        oplata.setVerticalSpacing(10)
        sposoby = QHBoxLayout()
        sposoby.setSpacing(0)
        oplata.addLayout(sposoby, 0, 0, 1, 2)
        oplata.setColumnStretch(0, 5)
        oplata.setColumnStretch(1, 5)
        self.knopka_nalichnyh = QPushButton("Наличные")
        self.knopka_karty = QPushButton("Карта")
        self.sposob_oplaty = QButtonGroup(self)
        for i, knopka in enumerate((self.knopka_nalichnyh, self.knopka_karty)):
            knopka.setObjectName("Segment")
            knopka.setCheckable(True)
            self.sposob_oplaty.addButton(knopka)
            knopka.setProperty("side", "left" if i == 0 else "right")
            sposoby.addWidget(knopka, 1)
        self.knopka_nalichnyh.setChecked(True)
        for i, summa in enumerate(SUMMY_OPLAT):
            knopka = QPushButton(f"+{summa}")
            knopka.setObjectName("PayButton")
            knopka.clicked.connect(obrabotchik(self, self.popolnit_balans, summa))
            oplata.addWidget(knopka, 0, i + 2)
            oplata.setColumnStretch(i + 2, 3)
        self.knopka_bonusov = ui.Plitka("Bonus")
        self.knopka_bonusov.clicked.connect(obrabotchik(self, self.spisat_bonusy))
        oplata.addWidget(self.knopka_bonusov, 1, 0, 1, 6)
        razmetka.addLayout(oplata)
        return blok_balansa

    def blok_vremeni(self):
        blok_taymera, razmetka = ui.kartochka("Работает")
        self.nazvanie_programmy = ui.nadpis("—", "Value")
        razmetka.addWidget(self.nazvanie_programmy)
        chisla = QGridLayout()
        chisla.setHorizontalSpacing(58)
        chisla.setVerticalSpacing(0)
        self.tekst_vremeni = ui.nadpis("0:00:00", "Huge")
        self.tekst_stoimosti = ui.nadpis(rubli(0), "Huge", ui.TEKST)
        self.tekst_stoimosti.setMinimumWidth(245)
        chisla.addWidget(ui.nadpis("Время", "Muted"), 0, 0)
        chisla.addWidget(ui.nadpis("Списано", "Muted"), 0, 1)
        chisla.addWidget(self.tekst_vremeni, 1, 0)
        chisla.addWidget(self.tekst_stoimosti, 1, 1)
        chisla.setColumnStretch(2, 1)
        razmetka.addLayout(chisla)
        self.ostalos_vremeni = ui.nadpis("")
        razmetka.addWidget(self.ostalos_vremeni)
        razmetka.addStretch()
        return blok_taymera

    def zapisat_platezh(self, seans, vid, summa):
        """Вызывать внутри транзакции. Одно пополнение — одна запись."""
        vneseno = seans["paid_in"] + summa
        if vneseno > Decimal("99999999.99"):
            return None
        self.svyaz.execute(
            "INSERT INTO payments (session_id, kind, amount, moment) VALUES (%s,%s,%s,%s)",
            (self.kod_seansa, vid, summa, seychas()),
        )
        return vneseno - seans["spent"]

    def prinyat_oplatu(self, vid, summa=None):
        if self.itog or not self.kod_seansa:
            return
        self.oshibka_oplaty.clear()
        if self.vklyuchenie and proshlo_sekund(self.vklyuchenie) >= self.vklyuchenie["max_sec"]:
            self.ostanovit_programmu()
        with self.svyaz.transaction():
            seans = blokirovat_seans(self.svyaz, self.kod_seansa)
            if not seans or seans["finished"] is not None:
                return
            if vid == "bonus":
                # Два терминала не должны потратить одни и те же бонусы.
                klient = self.svyaz.execute(
                    "SELECT id, bonus FROM clients WHERE id=%s FOR UPDATE", (seans["client_id"],)
                ).fetchone()
                summa = klient["bonus"] if klient else 0
            elif vid not in ("cash", "card") or summa not in SUMMY_OPLAT:
                return
            balans = self.zapisat_platezh(seans, vid, summa) if summa else None
            if balans is not None and vid == "bonus":
                self.svyaz.execute("UPDATE clients SET bonus=0 WHERE id=%s", (klient["id"],))
        if balans is None:
            self.oshibka_oplaty.setText("Нет доступных бонусов" if not summa else "Превышен лимит суммы")
        elif self.vklyuchenie:
            self.vklyuchenie["max_sec"] = limit_sekund(balans, self.vklyuchenie["tariff"])
        self.obnovit()

    def popolnit_balans(self, summa):
        self.prinyat_oplatu("card" if self.knopka_karty.isChecked() else "cash", summa)

    def spisat_bonusy(self):
        self.prinyat_oplatu("bonus")

    def zapustit_programmu(self, kod_programmy):
        if self.itog or not self.kod_seansa:
            return
        # Повторный выбор не должен обнулять уже прошедшее время.
        if self.vklyuchenie and self.vklyuchenie["program_id"] == kod_programmy:
            self.knopki_programm[kod_programmy].setChecked(True)
            return
        programma = self.svyaz.execute("SELECT * FROM programs WHERE id=%s", (kod_programmy,)).fetchone()
        if programma is None:
            self.obnovit()
            return
        if self.vklyuchenie:
            # Остаток мог измениться между отрисовкой кнопки и нажатием.
            sekundy = proshlo_sekund(self.vklyuchenie)
            ostatok = self.balans - plata(self.vklyuchenie, sekundy)
            est_vremya = sekundy < self.vklyuchenie["max_sec"]
            if est_vremya and limit_sekund(ostatok, programma["tariff"]) < 1:
                self.obnovit()
                return
            self.ostanovit_programmu(sekundy=sekundy)
        limit = limit_sekund(balans_seansa(self.svyaz, self.kod_seansa), programma["tariff"])
        if limit >= 1:
            self.vklyuchenie = {
                "session_id": self.kod_seansa,
                "program_id": kod_programmy,
                "started": seychas(),
                "clock": time.monotonic(),
                "tariff": programma["tariff"],
                "max_sec": limit,
                "name": programma["name"],
            }
        self.obnovit()

    def ostanovit_programmu(self, *, sekundy=None):
        """Пауза: включение закрывается и оплачивается, мойка при этом продолжается."""
        if self.vklyuchenie:
            zapisat_vklyuchenie(self.svyaz, self.vklyuchenie, sekundy=sekundy)
            self.vklyuchenie = None
            self.posledniy_balans = None
            self.obnovit()

    def zavershit_moyku(self):
        """«Завершить мойку»: программа останавливается, терминал показывает итог."""
        self.ostanovit_programmu()
        self.itog = True
        self.telefon_itoga.clear()
        self.obnovit()

    # ------------------------------------------------------ экран 3: итог мойки
    def ekran_itoga(self):
        stranica, razmetka_karty = self.stranica_klienta()
        razmetka_karty.addWidget(ui.nadpis("Мойка завершена", "Big"))

        setka = QGridLayout()
        razmetka_karty.addSpacing(22)
        setka.setVerticalSpacing(12)
        self.tekst_rashoda = ui.nadpis("", "SumAmount")
        self.tekst_ostatka = ui.nadpis("", "SumAmount")
        setka.addWidget(ui.nadpis("Потрачено", "SumText"), 0, 0)
        setka.addWidget(self.tekst_rashoda, 0, 1, Qt.AlignmentFlag.AlignRight)
        setka.addWidget(ui.nadpis("Остаток на балансе", "SumText"), 1, 0)
        setka.addWidget(self.tekst_ostatka, 1, 1, Qt.AlignmentFlag.AlignRight)
        razmetka_karty.addLayout(setka)
        razmetka_karty.addSpacing(22)

        # Для начисления бонусов телефон можно указать и при завершении мойки.
        razmetka_karty.addWidget(ui.nadpis("Телефон", "Muted"))
        razmetka_karty.addSpacing(6)
        self.telefon_itoga = self.pole_telefona(self.pokazat_nachislenie)
        razmetka_karty.addWidget(self.telefon_itoga)
        self.klient_itoga = ui.nadpis("", "Value")
        self.klient_itoga.setFixedHeight(50)
        razmetka_karty.addWidget(self.klient_itoga)
        self.tekst_nachisleniya = ui.nadpis("")  # сумма к зачислению или «Неверный номер»
        razmetka_karty.addSpacing(10)
        razmetka_karty.addWidget(self.tekst_nachisleniya)
        razmetka_karty.addSpacing(18)

        self.knopka_ok = knopka_deystviya(self, "ОК", self.podtverdit_itog, "StartButton")
        razmetka_karty.addWidget(self.knopka_ok)
        return stranica

    def pokazat_nachislenie(self):
        seans = self.svyaz.execute(
            "SELECT s.paid_in, s.spent, c.phone FROM session_totals s "
            "LEFT JOIN clients c ON c.id = s.client_id WHERE s.id=%s",
            (self.kod_seansa,),
        ).fetchone()
        ostatok = seans["paid_in"] - seans["spent"]
        self.tekst_rashoda.setText(rubli(seans["spent"]))
        self.tekst_ostatka.setText(rubli(ostatok))

        est_telefon = bool(seans["phone"])  # телефон введён в начале мойки
        self.telefon_itoga.setVisible(not est_telefon)
        self.klient_itoga.setVisible(est_telefon)
        self.klient_itoga.setText(skryt_telefon(seans["phone"]) if est_telefon else "")

        tekst = self.telefon_itoga.text().strip()
        if not est_telefon and tekst and not cifry_telefona(tekst):
            self.tekst_nachisleniya.setText("Неверный номер")
            self.knopka_ok.setEnabled(False)
            return
        k_nachisleniyu = summa_bonusa(seans["spent"], ostatok) if est_telefon or tekst else 0
        self.tekst_nachisleniya.setText(f"На бонусный счёт: <b>{rubli(k_nachisleniyu)}</b>")
        self.knopka_ok.setEnabled(True)

    def podtverdit_itog(self):
        """«ОК»: привязать введённый номер, закрыть мойку, освободить бокс."""
        if not self.itog or not self.kod_seansa or not self.knopka_ok.isEnabled():
            return
        cifry = cifry_telefona(self.telefon_itoga.text().strip())
        with self.svyaz.transaction():
            if cifry and not self.telefon_itoga.isHidden():
                self.svyaz.execute(
                    "UPDATE sessions SET client_id=%s WHERE id=%s", (nayti_klienta(self.svyaz, cifry), self.kod_seansa)
                )
            zakryt_seans(self.svyaz, self.kod_seansa)
        self.svyaz.execute("SELECT pg_advisory_unlock(%s,%s)", (BLOK_SEANSA, self.kod_seansa))
        self.kod_seansa = None
        self.itog = False
        # После «ОК» на том же месте появляется кнопка старта. Второй щелчок не должен занять бокс.
        self.start_razreshen_s = time.monotonic() + QApplication.doubleClickInterval() / 1000
        self.obnovit()

    # ----------------------------------------------------------- обновление
    def po_taymeru(self):
        if self.kod_seansa is None:
            if time.monotonic() - self.vremya_obnovleniya >= 0.5:
                self.obnovit_vybor()
            return
        if self.itog:
            return
        if time.monotonic() - self.vremya_obnovleniya >= 1:
            self.obnovit()
            return
        self.obnovit_vremya()

    def obnovit_vremya(self):
        if not self.vklyuchenie:
            return
        sekundy = proshlo_sekund(self.vklyuchenie)
        if sekundy >= self.vklyuchenie["max_sec"]:
            self.ostanovit_programmu()
            return
        cena = plata(self.vklyuchenie, sekundy)
        self.tekst_vremeni.setText(vremya(sekundy))
        self.tekst_stoimosti.setText(rubli(cena))
        ostalos = self.vklyuchenie["max_sec"] - sekundy
        self.ostalos_vremeni.setText("Осталось: <b>" + vremya(ostalos).removeprefix("0:") + "</b>")
        balans = self.balans - cena
        self.tekst_balansa.setText(rubli(balans))
        self.dostupnost_programm(balans)
        # Уведомление менеджеру без записи секундных отсчётов в таблицы.
        if self.posledniy_balans != (sekundy, balans):
            self.svyaz.execute(
                "SELECT pg_notify('wash_balance', %s)", (f"{self.kod_seansa}:{self.potracheno}:{balans}",)
            )
            self.posledniy_balans = (sekundy, balans)

    def dostupnost_programm(self, balans):
        for kod_programmy, tarif in self.tarify.items():
            aktivna = bool(self.vklyuchenie) and self.vklyuchenie["program_id"] == kod_programmy
            self.knopki_programm[kod_programmy].setEnabled(aktivna or limit_sekund(balans, tarif) >= 1)

    def obnovit(self):
        if self.kod_seansa is None:
            self.stranicy.setCurrentIndex(0)
            self.obnovit_vybor()
            return
        if self.itog:
            self.stranicy.setCurrentIndex(2)
            self.pokazat_nachislenie()
            return
        self.stranicy.setCurrentIndex(1)

        seans = self.svyaz.execute(
            "SELECT s.paid_in, s.spent, b.number, c.phone, c.bonus FROM session_totals s "
            "JOIN boxes b ON b.id = s.box_id "
            "LEFT JOIN clients c ON c.id = s.client_id WHERE s.id=%s",
            (self.kod_seansa,),
        ).fetchone()
        self.vremya_obnovleniya = time.monotonic()
        self.potracheno = seans["spent"]
        self.balans = balans = seans["paid_in"] - self.potracheno
        self.nomer_boksa.setText(f"Бокс № {seans['number']}")
        self.tekst_klienta.setText(skryt_telefon(seans["phone"]) if seans["phone"] else "")
        self.tekst_balansa.setText(rubli(balans))
        bonus = seans["bonus"] or 0
        self.knopka_bonusov.setText(f"Списать бонусы\n{rubli(bonus)}")
        self.knopka_bonusov.setEnabled(bonus > 0)

        self.tarify = {}
        programmy = self.svyaz.execute("SELECT * FROM programs ORDER BY id").fetchall()
        for kod in self.knopki_programm.keys() - {p["id"] for p in programmy}:
            ui.ubrat_plitku(self.spisok_knopok, self.knopki_programm.pop(kod))
        for nomer, programma in enumerate(programmy):
            kod_programmy = programma["id"]
            if kod_programmy not in self.knopki_programm:
                knopka = ui.Plitka("Program")
                knopka.clicked.connect(obrabotchik(self, self.zapustit_programmu, kod_programmy))
                self.spisok_knopok.insertWidget(nomer, knopka)
                self.knopki_programm[kod_programmy] = knopka
            plitka = self.knopki_programm[kod_programmy]
            aktivna = bool(self.vklyuchenie) and self.vklyuchenie["program_id"] == kod_programmy
            tarif = self.vklyuchenie["tariff"] if aktivna else programma["tariff"]
            plitka.setText(f"{programma['name']}\n{rubli(tarif)}/мин")
            plitka.setChecked(aktivna)
            self.tarify[kod_programmy] = tarif

        self.knopka_pauzy.setEnabled(self.vklyuchenie is not None)
        if self.vklyuchenie:
            self.nazvanie_programmy.setText(self.vklyuchenie["name"])
            self.obnovit_vremya()
        else:
            self.dostupnost_programm(balans)
            self.nazvanie_programmy.setText("—")
            self.tekst_vremeni.setText("0:00:00")
            self.tekst_stoimosti.setText(rubli(0))
            self.ostalos_vremeni.setText("")

    def obnovit_vybor(self):
        """Плитки боксов: занятые и стоящие на обслуживании недоступны."""
        self.vremya_obnovleniya = time.monotonic()
        boksy = self.svyaz.execute("SELECT * FROM boxes ORDER BY number").fetchall()
        ui.sverit_boksy(boksy, self.ryad_boksov, self.gruppa_boksov, self.knopki_boksov, "BoxChoice")
        for boks in boksy:
            plitka = self.knopki_boksov[boks["id"]]
            plitka.setText(f"Бокс № {boks['number']}\n{PODPISI_BOKSOV[boks['state']]}")
            plitka.setEnabled(boks["state"] == "free")
        svobodnye = [boks for boks in self.knopki_boksov.values() if boks.isEnabled()]
        # Если выбранный вручную бокс заняли, новый номер должен выбрать сам клиент.
        if not self.ruchnoy_vybor and svobodnye and not any(boks.isChecked() for boks in svobodnye):
            svobodnye[0].setChecked(True)
        self.pokazat_bonus()


# =============================================================================
#  3.2 Экран 4 — вход сотрудника
# =============================================================================
class OknoVhoda(QDialog):
    """Вход для сотрудника. Клиенту вход не нужен — терминал всегда открыт."""

    def __init__(self, svyaz, rol):
        super().__init__()
        self.svyaz = svyaz
        self.rol = rol
        self.sotrudnik = None
        self.setStyleSheet(ui.STILI)
        osnova = ui.ramka_okna(self, "Вход для сотрудника")
        self.setFixedSize(480, 375)
        soderzhimoe = QWidget()
        osnova.addWidget(soderzhimoe)
        razmetka = QVBoxLayout(soderzhimoe)
        razmetka.setContentsMargins(28, 24, 28, 24)
        razmetka.setSpacing(0)
        razmetka.addWidget(ui.nadpis("Менеджер" if rol == "manager" else "Владелец", "Value"))
        razmetka.addSpacing(16)
        razmetka.addWidget(ui.nadpis("Логин", "Muted"))
        razmetka.addSpacing(6)

        self.login = QLineEdit("manager" if rol == "manager" else "owner")
        razmetka.addWidget(self.login)
        razmetka.addSpacing(14)
        razmetka.addWidget(ui.nadpis("Пароль", "Muted"))
        razmetka.addSpacing(6)
        self.parol = QLineEdit()
        self.parol.setEchoMode(QLineEdit.EchoMode.Password)
        self.parol.setStyleSheet("letter-spacing: 3px;lineedit-password-character: 8226;")
        razmetka.addWidget(self.parol)
        razmetka.addSpacing(10)
        self.tekst_oshibki = ui.nadpis("", "Warning")
        razmetka.addWidget(self.tekst_oshibki)
        razmetka.addSpacing(20)
        otmena = QPushButton("Отмена")
        otmena.setAutoDefault(False)
        otmena.clicked.connect(self.reject)
        vhod = QPushButton("ВОЙТИ")
        vhod.setObjectName("Primary")
        vhod.setDefault(True)
        vhod.clicked.connect(obrabotchik(self, self.proverit_vhod))
        knopki = QHBoxLayout()
        knopki.setSpacing(12)
        knopki.addWidget(otmena, 1)
        knopki.addWidget(vhod, 1)
        razmetka.addLayout(knopki)
        self.parol.setFocus()

    def proverit_vhod(self):
        sotrudnik = self.svyaz.execute(
            "SELECT * FROM employees WHERE login=%s AND pwd_hash=%s AND role=%s",
            (self.login.text().strip(), hesh_parolya(self.parol.text()), self.rol),
        ).fetchone()
        if not sotrudnik:
            self.tekst_oshibki.setText("⚠ Неверный логин или пароль")
            return
        self.sotrudnik = sotrudnik
        self.accept()


# =============================================================================
#  3.3 Экран 5 — менеджер
# =============================================================================
class EkranMenedzhera(QWidget):
    """Один экран без вкладок: боксы, склад с поставкой, смена."""

    def __init__(self, svyaz, sotrudnik):
        super().__init__()
        self.svyaz = svyaz
        self.sotrudnik = sotrudnik
        self.knopki_boksov = {}
        self.balans_seychas = {}
        self.nomer_smeny = None
        self.svyaz.execute("LISTEN wash_balance")
        self.svyaz.add_notify_handler(self.poluchit_balans)

        osnova = QVBoxLayout(self)
        osnova.setContentsMargins(28, 24, 28, 24)
        osnova.setSpacing(12)

        # ---------- боксы
        zagolovok_boksov = ui.nadpis("БОКСЫ", "CardTitle")
        zagolovok_boksov.setFixedHeight(15)
        osnova.addWidget(zagolovok_boksov)
        self.ryad_boksov = QHBoxLayout()
        self.ryad_boksov.setSpacing(14)
        self.gruppa_boksov = QButtonGroup(self)
        self.gruppa_boksov.buttonClicked.connect(obrabotchik(self, self.obnovit_boksy))
        osnova.addWidget(ui.lenta_boksov(self.ryad_boksov, 140))

        stroka = QHBoxLayout()
        self.tekst_boksa = ui.nadpis("", "Shift")
        self.knopka_servisa = QPushButton("На обслуживание")
        self.knopka_servisa.clicked.connect(obrabotchik(self, self.izmenit_sostoyanie, "service"))
        self.knopka_vozvrata = QPushButton("Вернуть в работу")
        self.knopka_vozvrata.clicked.connect(obrabotchik(self, self.izmenit_sostoyanie, "free"))
        stroka.addWidget(self.tekst_boksa)
        stroka.addSpacing(3)
        stroka.addWidget(self.knopka_servisa)
        stroka.addWidget(self.knopka_vozvrata)
        stroka.addStretch()
        osnova.addLayout(stroka)

        self.niz = niz = QHBoxLayout()
        niz.setSpacing(18)
        osnova.addSpacing(8)
        niz.addWidget(self.blok_sklada(), 65)
        niz.addWidget(self.blok_smeny(), 51)
        osnova.addLayout(niz)
        osnova.addStretch()

        self.vybrat_material()
        self.obnovit()
        self.taymer = QTimer(self)
        self.taymer.timeout.connect(obrabotchik(self, self.obnovit))
        self.taymer.start(500)

    def blok_sklada(self):
        sklad, blok_sklada = ui.kartochka("Склад")
        self.tablica_sklada = ui.tablica(["Материал", "Ед.", "Остаток", "Минимум"])
        self.tablica_sklada.setMaximumHeight(174)
        blok_sklada.addWidget(self.tablica_sklada)
        blok_sklada.addSpacing(5)
        blok_sklada.addStretch()
        blok_sklada.addWidget(ui.nadpis("ПОСТАВКА", "CardTitle"))
        self.vybor_materiala = ui.VyborMateriala()
        for material in self.svyaz.execute("SELECT * FROM materials WHERE is_stock ORDER BY name"):
            self.vybor_materiala.addItem(material["name"], material["id"])
        self.vybor_materiala.currentIndexChanged.connect(obrabotchik(self, self.vybrat_material))
        self.pole_kolichestva = QDoubleSpinBox()
        self.pole_kolichestva.setRange(0, 1000000)
        self.pole_kolichestva.setDecimals(0)
        self.pole_ceny = QDoubleSpinBox()
        self.pole_ceny.setRange(0, 100000)
        self.knopka_postavki = knopka_deystviya(self, "Оприходовать", self.prinyat_postavku)
        self.forma_postavki = forma = QHBoxLayout()
        forma.setSpacing(12)
        for pole, dolya in [(self.vybor_materiala, 16), (self.pole_kolichestva, 10), (self.pole_ceny, 12), (self.knopka_postavki, 11)]:
            if pole is not self.knopka_postavki:
                pole.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            forma.addWidget(pole, dolya)
        blok_sklada.addLayout(forma)
        self.knopka_postavki.setEnabled(False)
        self.pole_kolichestva.valueChanged.connect(lambda znachenie: self.knopka_postavki.setEnabled(znachenie > 0))
        return sklad

    def blok_smeny(self):
        smena, blok_smeny = ui.kartochka("Смена")
        self.tekst_smeny = ui.nadpis("", "Shift")
        blok_smeny.addWidget(self.tekst_smeny)
        setka = QGridLayout(spacing=0)
        self.dannye_smeny = {}
        polya = {"n": "Моек", "cash": "Наличными", "card": "Картой", "bonus": "Бонусами", "revenue": "Выручка"}
        for i, (klyuch, zagolovok) in enumerate(polya.items()):
            opisanie = ui.nadpis(zagolovok)
            self.dannye_smeny[klyuch] = ui.nadpis("", "Strong")
            for yacheyka in (opisanie, self.dannye_smeny[klyuch]):
                yacheyka.setFixedHeight(31)
                yacheyka.setStyleSheet("border-bottom: 1px dashed #64748b")
            self.dannye_smeny[klyuch].setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            setka.addWidget(opisanie, i, 0)
            setka.addWidget(self.dannye_smeny[klyuch], i, 1)
        self.prichina_smeny = ui.nadpis("", "Caption")
        setka.addWidget(self.prichina_smeny, 5, 0, 1, 2)
        blok_smeny.addLayout(setka)
        blok_smeny.addStretch()
        self.knopka_smeny = knopka_deystviya(self, "", self.nazhat_smenu)
        self.smena_razreshena_s = 0.0
        blok_smeny.addWidget(self.knopka_smeny)
        return smena

    def resizeEvent(self, sobytie):
        super().resizeEvent(sobytie)
        uzko = self.width() < 1190
        self.niz.setStretch(1, 38 if uzko else 51)
        self.forma_postavki.setSpacing(8 if uzko else 12)
        for pole in (self.vybor_materiala, self.pole_kolichestva, self.pole_ceny):
            pole.setStyleSheet("font-size:14px; padding:0 5px;" if uzko else "")

    def poluchit_balans(self, uvedomlenie):
        if uvedomlenie.channel == "wash_balance":
            try:
                kod_seansa, potracheno, balans = uvedomlenie.payload.split(":")
                self.balans_seychas[int(kod_seansa)] = (Decimal(potracheno), Decimal(balans), time.monotonic())
            except (ValueError, ArithmeticError):
                return

    def otklyuchit_uvedomleniya(self):
        self.taymer.stop()
        self.svyaz.remove_notify_handler(self.poluchit_balans)
        self.svyaz.execute("UNLISTEN wash_balance")

    # ------------------------------------------------------------- действия
    def vybrannyy_boks(self):
        return next((i for i, knopka in self.knopki_boksov.items() if knopka.isChecked()), None)

    def izmenit_sostoyanie(self, sostoyanie):
        if sostoyanie not in ("free", "service"):
            return
        ozhidaemoe = "free" if sostoyanie == "service" else "service"
        self.svyaz.execute(
            "UPDATE boxes SET state=%s WHERE id=%s AND state=%s", (sostoyanie, self.vybrannyy_boks(), ozhidaemoe)
        )
        self.obnovit()

    def vybrat_material(self):
        """При выборе материала подставляются его единица и последняя цена."""
        material = self.svyaz.execute(
            "SELECT * FROM materials WHERE id=%s", (self.vybor_materiala.currentData(),)
        ).fetchone()
        self.pole_kolichestva.setValue(0)
        self.pole_kolichestva.setEnabled(material is not None)
        if material is None:
            return
        self.pole_kolichestva.setSuffix(f" {material['unit']}")
        self.pole_ceny.setSuffix(f" руб./{material['unit']}")
        self.pole_ceny.setValue(material["price"])

    def prinyat_postavku(self):
        kolichestvo = self.pole_kolichestva.value()
        if kolichestvo <= 0:
            return
        kod_materiala = self.vybor_materiala.currentData()
        cena = self.pole_ceny.value()
        with self.svyaz.transaction():
            self.svyaz.execute(
                "INSERT INTO receipts (material_id, qty, price, moment, employee_id) VALUES (%s,%s,%s,%s,%s)",
                (kod_materiala, kolichestvo, cena, seychas(), self.sotrudnik["id"]),
            )
            self.svyaz.execute(
                "UPDATE materials SET stock = stock + %s, price=%s WHERE id=%s", (kolichestvo, cena, kod_materiala)
            )
        self.pole_kolichestva.setValue(0)
        self.obnovit()

    def nazhat_smenu(self):
        """Сразу после закрытия второй щелчок не должен открыть следующую смену."""
        if time.monotonic() < self.smena_razreshena_s:
            return
        self.smenit_status_smeny()
        self.smena_razreshena_s = time.monotonic() + QApplication.doubleClickInterval() / 1000

    def smenit_status_smeny(self):
        """Открыть смену или закрыть её. При закрытии наличные за смену сдаются."""
        with self.svyaz.transaction():
            blokirovat_smeny(self.svyaz)
            smena = tekushchaya_smena(self.svyaz)
            # Учитываем реальное состояние БД, даже если на экране ещё старая кнопка.
            if smena and smena["id"] == self.nomer_smeny:
                nalichnye = self.itogi_smeny(smena["id"])["cash"]
                self.svyaz.execute(
                    "UPDATE shifts SET closed=%s, cash_out=%s WHERE id=%s AND closed IS NULL "
                    "AND NOT EXISTS (SELECT 1 FROM sessions WHERE shift_id=%s AND finished IS NULL)",
                    (seychas(), nalichnye, smena["id"], smena["id"]),
                )
            elif not smena and self.nomer_smeny is None:
                self.svyaz.execute(
                    "INSERT INTO shifts (employee_id, opened) VALUES (%s,%s)", (self.sotrudnik["id"], seychas())
                )
        self.obnovit()

    def itogi_smeny(self, kod_smeny):
        return self.svyaz.execute(
            "SELECT COALESCE(SUM(CASE WHEN p.kind='cash'  THEN p.amount END), 0) AS cash, "
            "       COALESCE(SUM(CASE WHEN p.kind='card'  THEN p.amount END), 0) AS card, "
            "       COALESCE(SUM(CASE WHEN p.kind='bonus' THEN p.amount END), 0) AS bonus "
            "FROM payments p JOIN sessions s ON s.id = p.session_id WHERE s.shift_id=%s",
            (kod_smeny,),
        ).fetchone()

    # ----------------------------------------------------------- обновление
    def obnovit(self):
        self.obnovit_boksy()
        self.obnovit_sklad()
        self.obnovit_smenu()

    def obnovit_boksy(self):
        self.balans_seychas = {
            klyuch: znachenie
            for klyuch, znachenie in self.balans_seychas.items()
            if time.monotonic() - znachenie[2] < 2.5
        }
        boksy = self.svyaz.execute(
            "SELECT b.*,s.id AS sid,s.paid_in,s.spent,c.phone FROM boxes b "
            "LEFT JOIN session_totals s ON s.box_id=b.id AND s.finished IS NULL "
            "LEFT JOIN clients c ON c.id=s.client_id ORDER BY b.number"
        ).fetchall()
        ui.sverit_boksy(boksy, self.ryad_boksov, self.gruppa_boksov, self.knopki_boksov, "BoxTile")
        if boksy and not self.gruppa_boksov.checkedButton():
            self.knopki_boksov[boksy[0]["id"]].setChecked(True)
        for boks in boksy:
            podpis = ""
            if boks["sid"]:
                telefon = skryt_telefon(boks["phone"]) if boks["phone"] else "без телефона"
                dannye = self.balans_seychas.get(boks["sid"])
                balans = dannye[1] if dannye and dannye[0] == boks["spent"] else boks["paid_in"] - boks["spent"]
                podpis = f"\n{telefon}\nБаланс: {rubli(balans)}"
            self.knopki_boksov[boks["id"]].setText(f"Бокс № {boks['number']}\n{PODPISI_BOKSOV[boks['state']]}{podpis}")

        kod = self.vybrannyy_boks()
        vybran = next((boks for boks in boksy if boks["id"] == kod), None)
        self.tekst_boksa.setText(f"Бокс № {vybran['number']}" if vybran else "Нет боксов")
        self.knopka_servisa.setEnabled(bool(vybran and vybran["state"] == "free"))
        self.knopka_vozvrata.setEnabled(bool(vybran and vybran["state"] == "service"))

    def obnovit_sklad(self):
        stroki, cveta = [], []
        for material in self.svyaz.execute("SELECT * FROM materials WHERE is_stock ORDER BY name"):
            ostatok = chislo(round(material["stock"], 2))
            stroki.append([material["name"], material["unit"], ostatok, chislo(material["min_stock"])])
            cveta.append(ui.KRASNYY if material["stock"] < material["min_stock"] else None)
        ui.zapolnit(self.tablica_sklada, stroki, cveta)

    def obnovit_smenu(self):
        smena = tekushchaya_smena(self.svyaz)
        self.nomer_smeny = smena["id"] if smena else None
        if not smena:
            self.tekst_smeny.setText("Смена закрыта")
            self.prichina_smeny.hide()
            for znachenie in self.dannye_smeny.values():
                znachenie.setText("—")
            self.knopka_smeny.setText("ОТКРЫТЬ СМЕНУ")
            self.knopka_smeny.setEnabled(True)
            return
        self.tekst_smeny.setText(f"№ {smena['id']} с {smena['opened']:%H:%M}")
        oplata = self.itogi_smeny(smena["id"])
        itogi = self.svyaz.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(s.spent), 0) AS spent, "
            "array_agg(b.number ORDER BY b.number) FILTER (WHERE s.finished IS NULL) AS active "
            "FROM session_totals s JOIN boxes b ON b.id=s.box_id WHERE s.shift_id=%s", (smena["id"],)
        ).fetchone()
        # После первой мойки смену можно закрыть без задержки.
        if itogi["n"]:
            self.smena_razreshena_s = 0.0
        self.dannye_smeny["n"].setText(str(itogi["n"]))
        for sposob in ("cash", "card", "bonus"):
            self.dannye_smeny[sposob].setText(rubli(oplata[sposob]))
        self.dannye_smeny["revenue"].setText(rubli(itogi["spent"]))
        self.knopka_smeny.setText("ЗАКРЫТЬ СМЕНУ")
        self.knopka_smeny.setEnabled(not itogi["active"])
        ui.prichina_blokirovki(self.prichina_smeny, itogi["active"])


# =============================================================================
#  3.4 Экраны 6 и 7 — владелец
# =============================================================================
class EkranVladelca(QWidget):
    def __init__(self, svyaz, sotrudnik):
        super().__init__()
        self.svyaz = svyaz
        osnova = QVBoxLayout(self)
        osnova.setContentsMargins(28, 24, 28, 24)
        self.vkladki = vkladki = QTabWidget()
        self.vkladki.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        vkladki.addTab(self.vkladka_otcheta(), "Отчёт")
        vkladki.addTab(self.vkladka_tarifov(), "Тарифы и нормы")
        osnova.addWidget(vkladki)
        self.postroit_otchet()
        self.obnovit_programmy()
        vkladki.currentChanged.connect(obrabotchik(self, self.obnovit_vkladku))

    def obnovit_vkladku(self):
        if self.vkladki.currentIndex():
            self.obnovit_programmy()
        else:
            self.postroit_otchet()
        if hasattr(self.window(), "razmer_okna"):
            self.window().razmer_okna()

    # ---------------------------------------------------------- экран 6: отчёт
    def vkladka_otcheta(self):
        stranica = QWidget()
        razmetka = QVBoxLayout(stranica)
        razmetka.setContentsMargins(0, 18, 0, 0)
        razmetka.setSpacing(16)

        self.data_ot = QDateEdit(QDate.currentDate().addDays(-30))
        self.data_do = QDateEdit(QDate.currentDate())
        for pole_daty in (self.data_ot, self.data_do):
            pole_daty.setDisplayFormat("dd.MM.yyyy")
            pole_daty.setFixedWidth(140)
        knopka = knopka_deystviya(self, "ПОСТРОИТЬ", self.postroit_otchet)
        self.oshibka_daty = ui.nadpis("", None, ui.KRASNYY)
        self.moek_s_programmoy = ui.nadpis("")
        self.moek_s_programmoy.hide()
        razmetka.addWidget(
            ui.ryad(
                ui.nadpis("Период с", "SumText"),
                self.data_ot,
                ui.nadpis("по", "SumText"),
                self.data_do,
                knopka,
                self.oshibka_daty,
                self.moek_s_programmoy,
            )
        )

        ryad_itogov = QHBoxLayout()
        ryad_itogov.setSpacing(12)
        self.pokazateli = {}
        for klyuch, zagolovok in (
            ("revenue", "Выручка"),
            ("cost", "Себестоимость"),
            ("profit", "Прибыль"),
            ("margin", "Маржа"),
            ("washes", "Моек"),
        ):
            blok, znachenie = ui.pokazatel(zagolovok, "—")
            self.pokazateli[klyuch] = znachenie
            ryad_itogov.addWidget(blok)
        razmetka.addLayout(ryad_itogov)

        self.tablica_otcheta = ui.tablica(
            ["Программа", "Включений", "Время работы", "Выручка", "Себестоимость", "Прибыль", "Маржа, %"]
        )
        self.tablica_otcheta.itemSelectionChanged.connect(self.pokazat_chislo_moek)
        razmetka.addWidget(self.tablica_otcheta, 1)
        return stranica

    def pokazat_chislo_moek(self):
        """Выбор строки показывает число моек с этой программой в том же периоде."""
        vydelennye = self.tablica_otcheta.selectedItems()
        if not vydelennye:
            self.moek_s_programmoy.clear()
            self.moek_s_programmoy.hide()
            return
        kolichestvo = self.tablica_otcheta.item(vydelennye[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        if kolichestvo is not None:
            self.moek_s_programmoy.setText(f"Моек с программой: {kolichestvo:,}".replace(",", " "))
            self.moek_s_programmoy.show()

    def postroit_otchet(self):
        self.moek_s_programmoy.clear()
        self.moek_s_programmoy.hide()
        self.tablica_otcheta.clearSelection()
        self.tablica_otcheta.setCurrentCell(-1, -1)
        nachalo = self.data_ot.date().toPyDate()
        konec = self.data_do.date().toPyDate()

        if konec < nachalo:
            self.oshibka_daty.setText("Дата окончания раньше начала")
            for metka in self.pokazateli.values():
                metka.setText("—")
            self.tablica_otcheta.setRowCount(0)
            return
        self.oshibka_daty.clear()
        moyki, programmy = self.dannye_otcheta(nachalo, konec)
        self.pokazat_itogi(moyki, programmy)
        self.stroki_otcheta(programmy)

    def dannye_otcheta(self, nachalo, konec):
        # В отчёт входит весь последний день. Верхняя граница в запросе не включается.
        granica = konec + timedelta(days=1) if konec < datetime.max.date() else datetime.max
        # Число моек и данные программ считываются одним запросом.
        otchet = self.svyaz.execute(
            """
            WITH by_program AS (
                SELECT p.id, p.name, COUNT(*) AS n, COUNT(DISTINCT a.session_id) AS washes,
                       SUM(a.seconds) AS sec, SUM(a.price) AS rev, SUM(a.cost) AS cost
                FROM activation_details a JOIN programs p ON p.id=a.program_id
                WHERE a.started >= %(first)s AND a.started < %(until)s
                GROUP BY p.id
            ), summary AS (
                SELECT COUNT(*) AS total_washes FROM sessions
                WHERE started >= %(first)s AND started < %(until)s
            )
            SELECT s.total_washes, p.* FROM summary s LEFT JOIN by_program p ON TRUE
            ORDER BY p.rev DESC, p.id
        """,
            {"first": nachalo, "until": granica},
        ).fetchall()
        moyki = otchet[0]["total_washes"]
        programmy = [zapis for zapis in otchet if zapis["id"] is not None]
        return moyki, programmy

    def pokazat_itogi(self, moyki, programmy):
        vyruchka = sum((zapis["rev"] for zapis in programmy), Decimal(0))
        zatraty = sum((zapis["cost"] for zapis in programmy), Decimal(0))
        pribyl = vyruchka - zatraty
        self.pokazateli["revenue"].setText(rubli(vyruchka))
        self.pokazateli["cost"].setText(rubli(zatraty))
        self.pokazateli["profit"].setText(rubli(pribyl))
        self.pokazateli["margin"].setText(f"{pribyl / vyruchka * 100:.1f} %".replace(".", ",") if vyruchka else "—")
        self.pokazateli["washes"].setText(f"{moyki:,}".replace(",", " "))

    def stroki_otcheta(self, programmy):
        stroki = []
        for zapis in programmy:
            pribyl_stroki = zapis["rev"] - zapis["cost"]
            dlitelnost = vremya_otcheta(zapis["sec"])
            stroki.append(
                [
                    zapis["name"],
                    f"{zapis['n']:,}".replace(",", " "),
                    dlitelnost,
                    rubli(zapis["rev"]),
                    rubli(zapis["cost"]),
                    rubli(pribyl_stroki),
                    f"{pribyl_stroki / zapis['rev'] * 100:.1f}".replace(".", ",") if zapis["rev"] else "0",
                ]
            )
        ui.zapolnit(self.tablica_otcheta, stroki)
        for i, programma in enumerate(programmy):
            self.tablica_otcheta.item(i, 0).setData(Qt.ItemDataRole.UserRole, programma["washes"])

    # ------------------------------------------------ экран 7: тарифы и нормы
    def vkladka_tarifov(self):
        stranica = QWidget()
        razmetka = QHBoxLayout(stranica)
        razmetka.setContentsMargins(0, 18, 0, 0)

        self.tablica_programm = ui.tablica(["Программа", "руб./мин"])
        self.tablica_programm.setFixedSize(340, 378)
        self.tablica_programm.itemSelectionChanged.connect(obrabotchik(self, self.pokazat_programmu))
        razmetka.setSpacing(22)
        razmetka.addWidget(self.tablica_programm, 0, Qt.AlignmentFlag.AlignTop)

        panel, razmetka_karty = ui.kartochka()
        self.nazvanie_programmy = ui.nadpis("", "Value")
        razmetka_karty.addWidget(self.nazvanie_programmy)
        self.pole_tarifa = QDoubleSpinBox()
        self.pole_tarifa.setRange(1, 1000)
        self.pole_tarifa.setFixedWidth(120)
        sohranit = knopka_deystviya(self, "СОХРАНИТЬ", self.sohranit_tarif)
        razmetka_karty.addWidget(ui.ryad(ui.nadpis("Тариф, руб./мин"), self.pole_tarifa, sohranit))

        razmetka_karty.addSpacing(9)
        razmetka_karty.addWidget(ui.nadpis("НОРМЫ РАСХОДА", "CardTitle"))
        self.tablica_norm = ui.tablica(["Материал", "Расход в минуту", "руб./мин"])
        razmetka_karty.addWidget(self.tablica_norm, 1)
        self.tekst_stoimosti = ui.nadpis("")
        razmetka_karty.addWidget(self.tekst_stoimosti)

        self.vybor_materiala = ui.VyborMateriala()
        for material in self.svyaz.execute("SELECT * FROM materials ORDER BY name"):
            self.vybor_materiala.addItem(f"{material['name']}, {material['unit']}", material["id"])
        self.vybor_materiala.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.pole_normy = QDoubleSpinBox()
        self.pole_normy.setRange(0, 1000)
        self.vybor_materiala.currentIndexChanged.connect(lambda: self.pole_normy.setValue(0))
        self.pole_normy.setFixedWidth(120)
        dobavit = QPushButton("Добавить")
        dobavit.setFixedWidth(104)
        dobavit.clicked.connect(obrabotchik(self, self.dobavit_normu))
        dobavit.setEnabled(False)
        self.pole_normy.valueChanged.connect(lambda znachenie: dobavit.setEnabled(znachenie > 0))
        ubrat = QPushButton("Убрать")
        ubrat.setFixedWidth(84)
        ubrat.clicked.connect(obrabotchik(self, self.ubrat_normu))
        ubrat.setEnabled(False)
        self.tablica_norm.itemSelectionChanged.connect(
            lambda: ubrat.setEnabled(bool(self.tablica_norm.selectedItems()))
        )
        razmetka_karty.addWidget(ui.ryad(self.vybor_materiala, self.pole_normy, dobavit, ubrat, rastyanut=False))
        razmetka.addWidget(panel, 1)
        return stranica

    def obnovit_programmy(self):
        programmy = self.svyaz.execute("SELECT id, name, tariff FROM programs ORDER BY id").fetchall()
        stroki = [[programma["name"], rubli(programma["tariff"]).removesuffix(" руб.")] for programma in programmy]
        vybor = next((i for i, p in enumerate(programmy) if p["id"] == self.kod_programmy()), 0)
        self.tablica_programm.blockSignals(True)
        ui.zapolnit(self.tablica_programm, stroki)
        for nomer, programma in enumerate(programmy):
            self.tablica_programm.item(nomer, 0).setData(Qt.ItemDataRole.UserRole, programma["id"])
        if programmy:
            self.tablica_programm.selectRow(vybor)
        self.tablica_programm.blockSignals(False)
        self.pokazat_programmu()

    def kod_programmy(self):
        yacheyka = self.tablica_programm.item(self.tablica_programm.currentRow(), 0)
        return yacheyka.data(Qt.ItemDataRole.UserRole) if yacheyka else None

    def pokazat_programmu(self):
        self.pole_normy.setValue(0)
        programma = self.svyaz.execute("SELECT * FROM programs WHERE id=%s", (self.kod_programmy(),)).fetchone()
        self.pole_tarifa.setEnabled(programma is not None)
        self.pole_normy.setEnabled(programma is not None and self.vybor_materiala.count() > 0)
        if programma is None:
            self.nazvanie_programmy.setText("Выберите программу")
            self.tablica_norm.setRowCount(0)
            self.tekst_stoimosti.clear()
            return
        self.nazvanie_programmy.setText(programma["name"])
        self.pole_tarifa.setValue(programma["tariff"])
        stroki, self.kody_norm = [], []
        for norma in self.svyaz.execute(
            "SELECT n.id, m.name, m.unit, n.per_minute, m.price FROM norms n "
            "JOIN materials m ON m.id = n.material_id WHERE n.program_id=%s "
            "ORDER BY CASE m.unit WHEN 'л' THEN 1 WHEN 'мл' THEN 2 ELSE 3 END, m.name",
            (programma["id"],),
        ):
            stroki.append(
                [norma["name"], f"{chislo(norma['per_minute'])} {norma['unit']}", rubli(rashod_materiala(norma, 60)[1])]
            )
            self.kody_norm.append(norma["id"])
        self.tablica_norm.setCurrentCell(-1, -1)
        self.tablica_norm.clearSelection()
        ui.zapolnit(self.tablica_norm, stroki)
        self.tekst_stoimosti.setText(
            f"Себестоимость: <b>{rubli(zatraty_za_minutu(self.svyaz, programma['id']))}</b> за минуту"
        )

    def sohranit_tarif(self):
        self.svyaz.execute(
            "UPDATE programs SET tariff=%s WHERE id=%s", (self.pole_tarifa.value(), self.kod_programmy())
        )
        self.obnovit_programmy()

    def dobavit_normu(self):
        """Добавить материал в нормы программы; если он уже есть — изменить расход."""
        if self.pole_normy.value() <= 0 or self.kod_programmy() is None:
            return
        self.svyaz.execute(
            "INSERT INTO norms (program_id, material_id, per_minute) VALUES (%s,%s,%s) "
            "ON CONFLICT (program_id, material_id) DO UPDATE SET per_minute = excluded.per_minute",
            (self.kod_programmy(), self.vybor_materiala.currentData(), self.pole_normy.value()),
        )
        self.pokazat_programmu()

    def ubrat_normu(self):
        nomer = self.tablica_norm.currentRow()
        if not self.tablica_norm.selectedItems() or not 0 <= nomer < len(self.kody_norm):
            return
        self.svyaz.execute("DELETE FROM norms WHERE id=%s AND program_id=%s", (self.kody_norm[nomer], self.kod_programmy()))
        self.pokazat_programmu()


# =============================================================================
#  4. Главное окно
# =============================================================================
class GlavnoeOkno(QMainWindow):
    """У каждого окна своё соединение с общей базой и собственная сессия."""

    ROLI = {"client": "Клиент", "manager": "Менеджер", "owner": "Владелец"}
    okna = []  # открытые окна (иначе Python удалит новое окно)

    def __init__(self):
        super().__init__()
        self.svyaz = podklyuchitsya()
        self.kod_seansa = None  # мойка этого окна, пока оно переключено на сотрудника
        self.byl_itog = False
        self.telefon_itoga = ""
        self.byl_sboy = False
        osnova = ui.ramka_okna(self, "АвтоМойка")
        self.shapka = self.sozdat_shapku()
        osnova.addWidget(self.shapka)
        self.soobshenie_bazy = ui.nadpis("", None, ui.KRASNYY)
        self.soobshenie_bazy.setWordWrap(True)
        self.soobshenie_bazy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.soobshenie_bazy.hide()
        osnova.addWidget(self.soobshenie_bazy)
        self.ekrany = QStackedWidget()
        self.ekrany.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        osnova.addWidget(self.ekrany, 1)
        try:
            self.smenit_rol("client")
        except psycopg.Error:
            self.svyaz.close()
            raise
        GlavnoeOkno.okna.append(self)

    def otkryt_terminal(self):
        try:
            GlavnoeOkno().show()
        except psycopg.Error:
            self.soobshenie_bazy.setText("Не удалось открыть терминал. Проверьте подключение к базе.")
            self.soobshenie_bazy.show()
        else:
            self.soobshenie_bazy.hide()

    def oshibka_bazy(self):
        """Не повторяем платёж, если результат операции на сервере неизвестен."""
        self.byl_sboy = True
        ekran = self.ekrany.currentWidget()
        if isinstance(ekran, (EkranKlienta, EkranMenedzhera)):
            ekran.taymer.stop()
        self.ekrany.setEnabled(False)
        self.shapka.setEnabled(False)
        self.soobshenie_bazy.setText(
            "Ошибка доступа к базе. Закройте это окно и запустите приложение заново. "
            "Перед повторной оплатой проверьте результат у менеджера."
        )
        self.soobshenie_bazy.show()
        self.svyaz.close()

    def razmer_okna(self, *_):
        if self.isMaximized() or not self.ekrany.count():
            return
        ekran = self.ekrany.currentWidget()
        if isinstance(ekran, EkranKlienta):
            shirina, vysota = 1040, (553, 716, 559)[ekran.stranicy.currentIndex()]
        elif isinstance(ekran, EkranMenedzhera):
            shirina, vysota = 1240, 710
        else:
            shirina, vysota = 1040, (556, 597)[ekran.vkladki.currentIndex()]
        rabochiy_stol = self.screen().availableGeometry()
        centr = self.geometry().center() if self.isVisible() else rabochiy_stol.center()
        self.resize(min(shirina, rabochiy_stol.width()), min(vysota, rabochiy_stol.height()))
        x = max(rabochiy_stol.left(), min(centr.x() - self.width() // 2, rabochiy_stol.right() - self.width() + 1))
        y = max(rabochiy_stol.top(), min(centr.y() - self.height() // 2, rabochiy_stol.bottom() - self.height() + 1))
        self.move(x, y)

    def sozdat_shapku(self):
        """Шапка: слева название, справа сотрудник и переключатель роли."""
        shapka = QFrame()
        shapka.setObjectName("Header")
        shapka.setFixedHeight(58)
        razmetka = QHBoxLayout(shapka)
        razmetka.setContentsMargins(22, 8, 22, 8)
        razmetka.addWidget(ui.nadpis("АвтоМойка", "HeaderTitle"))
        razmetka.addStretch()
        self.imya_polzovatelya = ui.nadpis("", "HeaderUser")
        razmetka.addWidget(self.imya_polzovatelya)
        razmetka.addSpacing(16)

        novyy_terminal = QPushButton("+ Терминал")
        novyy_terminal.setObjectName("RoleButton")
        novyy_terminal.clicked.connect(self.otkryt_terminal)
        razmetka.addWidget(novyy_terminal)
        razmetka.addSpacing(8)

        self.knopka_roli = ui.KnopkaRoli()
        self.knopka_roli.setObjectName("RoleButton")
        menyu = QMenu(self)
        menyu.setStyleSheet(ui.STILI)
        menyu.setFixedWidth(160)
        self.deystviya = {}
        for klyuch, imya in self.ROLI.items():
            deystvie = QAction(imya, self)
            deystvie.triggered.connect(obrabotchik(self, self.smenit_rol, klyuch))
            menyu.addAction(deystvie)
            self.deystviya[klyuch] = deystvie
        self.knopka_roli.clicked.connect(
            lambda: menyu.popup(
                self.knopka_roli.mapToGlobal(self.knopka_roli.rect().bottomRight()) - QPoint(menyu.width() - 1, -9)
            )
        )
        razmetka.addWidget(self.knopka_roli)
        return shapka

    def smenit_rol(self, rol):
        if rol == "client" and isinstance(self.ekrany.currentWidget(), EkranKlienta):
            return
        if rol == "client":
            ekran, polzovatel = EkranKlienta, ""
        else:
            dialog = OknoVhoda(self.svyaz, rol)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            ekran = EkranMenedzhera if rol == "manager" else EkranVladelca
            polzovatel = dialog.sotrudnik["fio"]

        self.ostanovit_aktivnuyu_programmu()
        if isinstance(self.ekrany.currentWidget(), EkranMenedzhera):
            self.ekrany.currentWidget().otklyuchit_uvedomleniya()
        if self.ekrany.count() and isinstance(self.ekrany.widget(0), EkranKlienta):
            klient = self.ekrany.widget(0)
            self.kod_seansa = klient.kod_seansa
            self.byl_itog = klient.itog
            self.telefon_itoga = klient.telefon_itoga.text() if klient.itog else ""
            klient.taymer.stop()
        while self.ekrany.count():
            staryy_ekran = self.ekrany.widget(0)
            self.ekrany.removeWidget(staryy_ekran)
            staryy_ekran.deleteLater()
        if rol == "client":
            klient = ekran(self.svyaz, self.kod_seansa)
            self.ekrany.addWidget(klient)
            if self.byl_itog and self.kod_seansa:
                klient.itog = True
                klient.telefon_itoga.setText(self.telefon_itoga)
                klient.obnovit()
                self.telefon_itoga = ""
            klient.stranicy.currentChanged.connect(self.razmer_okna)
        else:
            self.ekrany.addWidget(ekran(self.svyaz, dialog.sotrudnik))
        self.imya_polzovatelya.setText(polzovatel)
        self.knopka_roli.setText(self.ROLI[rol] + "    ")
        for klyuch, deystvie in self.deystviya.items():
            deystvie.setFont(ui.shrift(15, klyuch == rol))
        self.razmer_okna()

    def ostanovit_aktivnuyu_programmu(self):
        """Работающая программа оплачивается до ухода с экрана клиента или выхода."""
        if self.ekrany.count() and isinstance(self.ekrany.widget(0), EkranKlienta):
            self.ekrany.widget(0).ostanovit_programmu()

    def closeEvent(self, sobytie):
        """Окно закрыли посреди мойки — мойка завершается, бокс освобождается."""
        tekushiy = self.ekrany.currentWidget()
        if isinstance(tekushiy, (EkranKlienta, EkranMenedzhera)):
            tekushiy.taymer.stop()
        try:
            if not self.byl_sboy:
                self.ostanovit_aktivnuyu_programmu()
                if isinstance(tekushiy, EkranKlienta):
                    self.kod_seansa = tekushiy.kod_seansa
                if self.kod_seansa is not None:
                    zakryt_seans(self.svyaz, self.kod_seansa)
                if isinstance(tekushiy, EkranMenedzhera):
                    tekushiy.otklyuchit_uvedomleniya()
        except psycopg.Error:
            self.oshibka_bazy()
            sobytie.ignore()
            return
        self.svyaz.close()
        if self in GlavnoeOkno.okna:
            GlavnoeOkno.okna.remove(self)
        sobytie.accept()


def zapusk():
    try:
        sozdat_bazu()
        with podklyuchitsya() as svyaz:
            zakryt_prervannye_seansy(svyaz)
    except psycopg.Error:
        print("Не удалось открыть базу PostgreSQL. Проверьте сервер и настройки подключения.")
        sys.exit(1)

    QLocale.setDefault(QLocale(QLocale.Language.Russian))  # дробные числа — через запятую
    prilozhenie = QApplication(sys.argv)
    prilozhenie.setStyle("Fusion")
    prilozhenie.setStyleSheet(ui.STILI)
    try:
        okno = GlavnoeOkno()
    except psycopg.Error:
        print("Не удалось открыть терминал. Проверьте подключение к базе.")
        sys.exit(1)
    okno.show()
    sys.exit(prilozhenie.exec())


if __name__ == "__main__":
    zapusk()
