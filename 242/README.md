# CampusDesk Student Manager

A lightweight student management web app backed by SQLite. It runs on Python's standard library and needs no third-party packages.

## Features

- Add, edit, search, filter, and delete student records
- Dashboard counts for total students, active students, students on leave, and programs
- Unique email addresses and server-side validation
- Export the current search results to CSV
- Responsive layout for desktop and mobile

## Run

From this directory, start the app:

```powershell
& .\.venv\Scripts\python.exe .\server.py
```

If you are not using the included virtual environment, use `python .\server.py`.
Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. The SQLite database is created as `students.db` on first run. Stop the server with Ctrl+C.

## Test

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

Student data stays in the local SQLite database. This starter app is intended for local use and does not include user accounts or network-facing deployment hardening.
