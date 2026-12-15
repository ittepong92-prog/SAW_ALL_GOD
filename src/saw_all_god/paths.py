from pathlib import PurePosixPath


def validate_repo_path(value: str) -> str:
    """Validate a repository-relative path before sending it to the GitHub API."""
    if not value or "\\" in value or "\x00" in value:
        raise ValueError("Repository path must be a non-empty POSIX relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in value.split("/")):
        raise ValueError("Repository path must not be absolute or contain dot segments")
    return path.as_posix()
