"""G30 Y1 and Y2: the plain checks for a YAML file in a build (the agent list).

Plain text checks always run. The structure check needs PyYAML, which is not a pinned library:
it is imported inside `load_yaml_text` only, so a server without it gets a warning, never a fail.
"""

NO_PYYAML = "YAML structure not checked: PyYAML is not installed on the server."


class YamlLoadError(Exception):
    """The file is not valid YAML. `line` is 1-based, 0 when unknown."""

    def __init__(self, message: str, line: int = 0) -> None:
        super().__init__(message)
        self.line = line


class YamlMissing(Exception):
    """PyYAML cannot be imported here."""


def is_yaml_path(path: str) -> bool:
    return path.lower().endswith((".yaml", ".yml"))


def load_yaml_text(text: str) -> object:
    """The one place that touches PyYAML (tests replace this function)."""
    try:
        import yaml  # noqa: PLC0415 (optional library, see the module note)
    except ImportError as error:
        raise YamlMissing from error
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        reason = str(getattr(error, "problem", error))
        raise YamlLoadError(reason, mark.line + 1 if mark else 0) from error


def yaml_file_problems(text: str) -> tuple[list[str], list[str]]:
    """(problems, warnings) for one YAML file. Problems fail the round (A13), warnings never do."""
    if not text.strip():
        return ["The YAML file is empty."], []
    for number, line in enumerate(text.splitlines(), start=1):
        if "\t" in line:
            return [f"Line {number}: the YAML file has a tab character. Use spaces."], []
    try:
        load_yaml_text(text)
    except YamlMissing:
        return [], [NO_PYYAML]
    except YamlLoadError as error:
        where = f"Line {error.line}: " if error.line else ""
        return [f"{where}the YAML file does not load: {error}."], []
    return [], []
