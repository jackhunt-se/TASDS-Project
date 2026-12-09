# TASDS Digital System

**A role-based desktop business management application built with Python, CustomTkinter and SQLite.**

![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-D21F3C)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/Testing-unittest-238636)

![Owner dashboard](docs/screenshots/dashboard.png)

## Contents

[Overview](#overview) · [Features](#features) · [Getting started](#getting-started) · [Architecture](#architecture) · [Refactoring case study](#refactoring-case-study) · [Testing](#testing) · [Screenshots](#screenshots)

## Overview

TASDS Digital System was originally developed as an A-Level programming project to manage the day-to-day operations of an engineering business. It combines job tracking, staff scheduling, fleet management, stock control and financial records in one desktop application.

The original application was written in a single 2,885-line Python file. I revisited it while studying Software Engineering at Bournemouth University, using an AI-assisted, incremental refactoring process to separate the interface from the business logic, improve data integrity and add regression tests. The aim was to preserve the original functionality while making the code easier to understand, maintain and extend.

## Features

| Area | Functionality |
| --- | --- |
| Authentication | Owner, administrator and worker accounts; salted PBKDF2 password hashes; session management and permission checks |
| Dashboard | Role-aware sidebar navigation and live-on-refresh counts for open jobs, weekly shifts and inventory records |
| Scheduling | Weekly timetable, colour-coded engineers, same-day shifts and overlap prevention |
| Payroll | Owner-only monthly scheduled pay estimates calculated with `Decimal` |
| Fleet | Engineer and van records, mileage validation and transactional van reassignment |
| Inventory | Shared materials and parts service, stock adjustments and atomic change logging |
| Jobs | Customer records, engineer assignment and job lifecycle with start and completion dates |
| Finance | Owner-only cash logs, validated amounts and exact integer-penny storage for new transactions |

## Getting started

### Requirements

- Python 3.12 or 3.13 recommended
- Tkinter (included in the standard Windows Python installation)
- A desktop environment; the application is not a web server

Download or clone the repository, then open its folder in VS Code. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

On first launch, create an owner account. The application generates its local SQLite database automatically. Subsequent registrations create worker accounts, which the owner can promote to administrator. Press F11 to toggle fullscreen, or Escape to exit.

### Explore with fictional data

```powershell
python demo_data.py
python main.py --demo
```

Choose a new demo-only password when prompted. Use ID `1` for the demo owner, `2` for the administrator, or `3` for the worker. All three use the password you chose. The demo contains fictional engineers, customers, vehicles, jobs, shifts, stock and cash records. Shifts are generated for the week in which the demo is created.

Demo mode uses a separate local `TASDS_DIGITAL_SYSTEM/demo.db` file. The seed script refuses to overwrite an existing demo database. Run `python main.py` without `--demo` to return to your normal database. Neither database belongs in version control.

## Architecture

The project uses a layered design: the GUI delegates to feature-specific services, which validate inputs, enforce permissions and access SQLite. Services can be tested independently of the interface.

![TASDS layered architecture](docs/architecture.svg)

| File or module | Responsibility |
| --- | --- |
| [`main.py`](main.py), [`ui.py`](ui.py) | Entry point, application lifecycle and navigation |
| [`auth.py`](auth.py) | Password hashing, session and role checks |
| [`dashboard.py`](dashboard.py), [`dashboard_stats.py`](dashboard_stats.py) | Role-based dashboard and overview counts |
| [`components.py`](components.py) | Shared CustomTkinter styling and widgets |
| [`inventory.py`](inventory.py), [`fleet.py`](fleet.py) | Stock, engineers and vehicle services |
| [`scheduling.py`](scheduling.py), [`payroll.py`](payroll.py) | Shift validation and pay calculations |
| [`jobs.py`](jobs.py), [`finance.py`](finance.py) | Customer jobs and financial records |
| [`inventory_ui.py`](inventory_ui.py), [`fleet_ui.py`](fleet_ui.py), [`scheduling_ui.py`](scheduling_ui.py), [`business_ui.py`](business_ui.py) | Feature-specific graphical interfaces |
| [`database.py`](database.py), [`schema.sql`](schema.sql) | Database creation, schema and migrations |
| [`demo_data.py`](demo_data.py) | Isolated fictional demonstration data |
| [`tests/`](tests/) | Automated regression tests |

## Refactoring case study

| Original implementation | Refactored implementation |
| --- | --- |
| One 2,885-line script | Feature-specific services, views and a small entry point |
| Plaintext passwords | Salted PBKDF2-HMAC-SHA256 password hashing |
| Repeated role menus and forms | Declarative dashboard and reusable components |
| UI callbacks performing SQL | Service methods responsible for validation and persistence |
| Opening engineer lists could delete shifts | Non-destructive monthly scheduled pay calculation |
| Stock update and log not protected from partial failure | Atomic transactions and rollback |
| Hardcoded customer ID | Customer table and migrated foreign key relationships |
| Floating-point cash calculations | Decimal arithmetic and integer-penny storage for new cash records |
| No automated tests | Regression suite using temporary or in-memory databases |

The main GUI module was reduced to 325 lines at Stage 8 (approximately 89% smaller than the original monolithic file). This compares the central file, not the entire codebase: extracted modules and tests intentionally remain part of the project.

A key technical example is shift conflict detection. For two validated same-day intervals, a conflict exists when `a_start < b_end and b_start < a_end`. This permits adjacent shifts while rejecting overlapping bookings. The service rechecks conflicts inside a write transaction when saving, preventing stale availability checks from allowing a double booking.

## Testing

```powershell
python -m unittest discover -s tests -v
```

The regression suite includes 79 tests covering authentication, permissions, dashboard configuration, inventory, fleet, scheduling, payroll, customer migration, job transitions, finance and isolated demo creation. Tests use temporary or in-memory SQLite databases instead of the normal application database.

A GitHub Actions workflow runs the regression suite on Windows with Python 3.12 and 3.13, checks dependencies, compiles the code and checks GUI imports. CI results are available in the repository's [Actions tab](../../actions).

To check the real graphical interface on a desktop:

```powershell
python smoke_gui.py
```

This briefly opens the registration, login and dashboard screens using a temporary database. It is a startup smoke check, not a comprehensive GUI test suite.

## Scope and limitations

This is an educational desktop application, not production accounting, HR or payroll software. Pay is estimated from scheduled hours and current hourly rates, not attendance. Overnight shifts are unsupported. The simplified coursework VAT assumptions are retained. Legacy cash records, inventory prices and hourly rates still use the original floating-point fields. Local application permissions do not protect against someone with direct access to the database file. Historical customer relationships were inferred from names where the original database lacked valid links.

## Development

Originally created as an A-Level project and subsequently revisited as part of my software engineering portfolio. The refactor was developed iteratively with AI assistance and local verification. The project demonstrates relational modelling, GUI development, input validation, transaction management, authentication and automated testing.

## Screenshots


### Log-in

![Log-in](docs/screenshots/login.png)

### Dashboard

![Dashboard](docs/screenshots/dashboard.png)

### Engineer Timetable

![Engineer Timetable](docs/screenshots/timetable.png)

### Engineers

![Engineers](docs/screenshots/engineers.png)

### Jobs

![Jobs](docs/screenshots/jobs.png)

### Materials

![Materials](docs/screenshots/materials_stock.png)

### Parts

![Parts](docs/screenshots/parts_stock.png)

### Stock Tracking

![Stock Tracking](docs/screenshots/stock_changes.png)

### Cash Log

![Cash Log](docs/screenshots/cash_log.png)
