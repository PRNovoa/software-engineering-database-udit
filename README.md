# Database Exercise

Database exercise for the Software Engineering course. The project currently
contains the initial scaffolding for a file-backed key-value database written in
Python.

> [!NOTE]
> See [docs/design.md](docs/design.md) for how the database works and why.

## Requirements

| | |
|---|---|
| **Python** | `>=3.11,<3.16` (3.11–3.15) |
| **Runtime dependencies** | No dependencies beyond the Python standard library |
| **Development dependencies** | `pytest>=8.0` |
| **Build dependencies** | `setuptools>=61.0` |

## Setup

Use the latest patch release of Python 3.11, 3.12, 3.13, 3.14 or 3.15.
These are the [currently supported stable versions](https://devguide.python.org/versions/).
Check your installed version with `python3 --version`, or `py --list` on Windows.
If it is outside this range, [install a supported version](https://www.python.org/downloads/)
before creating the virtual environment.

```sh
git clone https://github.com/PRNovoa/software-engineering-database-udit.git
cd software-engineering-database-udit
```

The commands below use Python 3.15. Replace `3.15` with your installed supported
version, for example `3.13`.

On Linux/macOS:

```sh
python3.15 -m venv .venv
source .venv/bin/activate
```

On Windows (Command Prompt):

```bat
py -3.15 -m venv .venv
.venv\Scripts\activate
```

Install the project and its development dependencies, including `pytest`, in
editable mode:

```sh
python -m pip install --editable ".[dev]"
```

## Testing

Run the test suite with `pytest`:

```sh
pytest
```

The test suite is configured to run with pytest.

> [!IMPORTANT]
> See [CONTRIBUTING.md](CONTRIBUTING.md) for branch, test, and approval
> requirements.

## Authors

| |
|---|
| Iván Herrera |
| Pablo Novoa |
| Carlos Parra |
| Gonzalo Pérez Fernández-Corugedo |

---

<sub>The formatting of this document was made with AI help. The content, the design decisions and the code are our own work.</sub>
