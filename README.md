# Biewer Terrier CZ Portal Search

Simple Python fetching app for searching **Biewer Terrier** listings on Czech insertion/classified portals:

- Bazoš.cz
- Sbazar.cz

## Features

- Fetches live listing data from multiple portals
- Normalized output fields:
  - portal
  - title
  - url
  - price
  - location
  - date
  - snippet
- CLI output (human-readable or JSON)
- Tiny built-in web app + JSON API

## Requirements

- Python 3.10+ (tested with Python 3.12)
- `requests` package

Install dependency:

```bash
pip install requests
```

## Usage

### 1) CLI search

```bash
python3 app.py -q "biewer terrier"
```

### 2) CLI JSON output

```bash
python3 app.py -q "biewer terrier" --json
```

### 3) Run local web app

```bash
python3 app.py --serve --host 127.0.0.1 --port 8000
```

Open:

- http://127.0.0.1:8000
- JSON API: http://127.0.0.1:8000/api/search?q=biewer+terrier

## Notes

- Portal HTML can change over time; parsing rules may need small updates later.
- Data is fetched at request time; no local database is used.
