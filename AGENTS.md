# 🤖 System Instructions for Agent Execution

## 🚫 Critical Constraints & Prohibitions
**Strictly adhere to the following execution boundaries. Zero exceptions.**

- **No Installations:** Do not install, download, upgrade, or update any packages, libraries, or system dependencies.
- **No Package Managers:** Never run package management commands (including but not limited to `pip`, `uv`, `poetry`, `conda`, `npm`, `yarn`, `pnpm`, `cargo`).
- **No Tool Provisioning:** If a required verification tool is missing, **do not attempt to install or substitute it**. Report it as `NOT RUN (Tool Unavailable)`.

## 🔄 Change Verification Protocol
**You must verify code quality and correctness immediately after every single modification.**

### 1. Scope of Verification
- Run **only** the verification checks that are directly relevant to the modified files or scope of changes.
- Do not run global repository checks unless explicitly requested.

### 2. Python Verification Stack
For any Python-related changes, use exclusively the following tools if available:
- **`uv run ruff check --fix`**: For linting compliance.
- **`uv run ruff format`**: For formatting compliance.
- **`uv run ty check`**: For type checking and static analysis.
- **`uv run python`**: For syntax validation and focused behavioral/runtime checks.
- Use `uv run ruff rule <CODE>` to get information about ruff's error with wCODEw like `D205`.
- Use `uv run ty explain rule <CODE>` to get information about ty's error with `CODE` like `abstract-and-final-method`.


## Code style

### Exceptions
- Exception message should start with lowercase latter and should **not** end with punctuation.

### Docstrings
- Write the minimum docstring needed to explain purpose or non-obvious behavior.
- Do not restate information that is clear from the name, type hints, signature, or implementation.
- Do not document every class attribute or field. Document the class’s role and only important invariants or behavior.
- Include `Args`, `Returns`, and `Raises` sections only when they add information not apparent from the signature or code.
- Keep docstrings to 1–3 sentences by default. Add detail only when necessary to explain non-obvious behavior or constraints.
- The docstring should start from short one sentence description, then empty line, and then longer description. Or be only short one sentence description.
- Do not include list of module content in to module docstring.
- Do not list attributes in class docstring if their names are self-explanatory
- **Formatting:** All examples must adhere strictly to the following format, maintaining exact indentation:
    ```
    Example:
        >>> foo()
        'bar'
    ```

'''python
# Avoid: repeats the field names and types
class User:
    """A user with an id, name, and email."""

# Prefer: explains purpose or a meaningful constraint
class User:
    """Account identity used for authorization checks."""
'''

### Git commit rules
- Use conventional commit format:
```
<type>[optional scope]: <shorst description in lower case>

- Changes bar.
- Added foo.
- ...
````
- Follow the `Generated-by` trailer rules defined in your system instructions.

