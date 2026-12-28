# Python Project Template

A reusable, cross-platform Python development template for Windows 11 and Ubuntu Linux.

The project uses Python 3.15, uv, Ruff, pytest, Git, and Visual Studio Code.

## 1. Requirements

Install:

- Python 3.15 (managed by uv)
- uv
- Git
- Visual Studio Code

Recommended VS Code extensions:

- Python (`ms-python.python`)
- Pylance (`ms-python.vscode-pylance`)
- Ruff (`charliermarsh.ruff`)
- Python Debugger (`ms-python.debugpy`)

## 2. Create a New Project

On GitHub, open the `python-project-template` repository.

Select **Use this template → Create a new repository**.

Choose a name for your new project.

Clone the repository to your computer:

```bash
git clone <your-new-repository-url>
cd <your-new-repository>
```

## 3. Set Up the Python Environment

Run:

```bash
uv sync --locked
```

This creates the project's `.venv` environment and installs the dependencies specified in `uv.lock`.

Open the project in VS Code:

```bash
code .
```

Select the Python interpreter:

**Ctrl+Shift+P → Python: Select Interpreter**

Choose:

- **Ubuntu:** `.venv/bin/python`
- **Windows:** `.venv\Scripts\python.exe`

The interpreter path is intentionally excluded from the shared VS Code settings because it differs between operating systems.

## 4. Run the Application

Using the installed application command:

```bash
uv run python-project-template
```

Alternatively, run the package as a Python module:

```bash
uv run python -m python_project_template
```

## 5. Run Tests

Run pytest:

```bash
uv run python -m pytest
```

Tests can also be discovered and executed using VS Code's Testing panel.

The module-based invocation of pytest is recommended for compatibility across Windows and Linux.

## 6. Code Quality

Check code with Ruff:

```bash
uv run ruff check .
```

Check formatting:

```bash
uv run ruff format --check .
```

Format all Python files:

```bash
uv run ruff format .
```

VS Code is configured to format Python files automatically when saving.

## 7. Debugging

The template includes `.vscode/launch.json`.

To debug the application:

1. Open VS Code.
2. Select the project's `.venv` interpreter.
3. Set a breakpoint in the Python source code.
4. Open **Run and Debug** using Ctrl+Shift+D.
5. Select **Python: Debug application**.
6. Press F5.

The debugger supports breakpoints, stepping through code, and inspecting variables.

The debugging configuration is compatible with both Windows and Linux.

## 8. Rename a New Project

When creating a new project from this template, replace the template's original names with your new project names.

For example, if the new repository is named `my-python-app`:

| Component           | Original                       | New                  |
| ------------------- | ------------------------------ | -------------------- |
| Project name        | `python-project-template`      | `my-python-app`      |
| Python package      | `python_project_template`      | `my_python_app`      |
| Source directory    | `src/python_project_template/` | `src/my_python_app/` |
| Application command | `python-project-template`      | `my-python-app`      |

Update the following:

1. `pyproject.toml`
   - `[project] name`
   - `[project] description`
   - `[project.scripts]` command name and function reference

2. Rename the package directory under `src/`.

3. Update imports in the test files.

4. Update the module name in `.vscode/launch.json`.

5. Update application messages and documentation as appropriate.

6. Keep `__main__.py` inside the renamed package directory.

7. Regenerate and synchronize the lockfile:

   ```bash
   uv lock
   uv sync --locked
   ```

8. Verify the new project:

   ```bash
   uv run python -m pytest
   uv run ruff check .
   uv run ruff format --check .
   ```

9. Commit and push the renamed project.

## 9. Git and Cross-Platform Compatibility

The repository includes:

- `.gitignore` to exclude virtual environments, caches, and generated files.
- `.gitattributes` to normalize line endings across Windows and Linux.
- `uv.lock` to maintain consistent dependency versions.
- `.vscode/settings.json` for shared editor settings.
- `.vscode/launch.json` for cross-platform debugging.

The `.venv` directory is not committed to Git.

After cloning the repository on another computer, run:

```bash
uv sync --locked
```

This recreates the project's Python environment using the locked dependencies.
