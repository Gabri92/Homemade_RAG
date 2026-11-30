"""What the hosted demo receives, and the check that keeps the reference book out (ADR 0014).

The Space gets an explicit list of files: the code, the documents' list and their experiment
configs, and for each curated document only its `book.json` and its index. Everything is
checked before a single file is copied: an ePub or PDF, the on-disk caches, secrets, the
reference book's files, or any other file under `data/` stop the whole copy. The copy goes
into an empty folder, with an attribution file for the documents (ADR 0010), and the author
uploads that folder.

Every path is relative to `root`, the project folder, as the configs' paths are. The files
of `space/` land at the Space's root, every other file at its own path.
"""

import shutil
from collections.abc import Iterable, Sequence
from pathlib import Path

from homerag.config import DocumentEntry, ExperimentConfig, load_experiment
from homerag.index import INDEX_ROOT, index_dir
from homerag.ingest import load_book

# The Space's own files (README with its settings, app.py, requirements.txt): at its root.
SPACE = Path("space")
# What the Space runs: its own files and the package, whole (app.py puts `src/` on the path).
CODE = (SPACE, Path("src/homerag"), Path("pyproject.toml"), Path("uv.lock"))
# The reference book's experiment config: its document and index are never deployed.
REFERENCE_CONFIG = Path("configs/experiments/baseline.yaml")
ATTRIBUTION = Path("ATTRIBUTION.md")

DATA = Path("data")
CACHE = DATA / "cache"
SOURCE_SUFFIXES = {".epub", ".pdf"}


def code_files(root: Path) -> list[Path]:
    """Every file of the code to deploy, without Python's bytecode caches."""
    files = []
    for item in CODE:
        if (root / item).is_file():
            files.append(item)
            continue
        for path in sorted((root / item).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                files.append(path.relative_to(root))
    return files


def document_data(entry: DocumentEntry, root: Path) -> tuple[ExperimentConfig, list[Path]]:
    """A curated document's config and its deployed data: its `book.json` and the files of
    its index, which must exist (`homerag ingest` and `homerag index` build them)."""
    cfg = load_experiment(root / entry.config)
    folder = index_dir(load_book(root / cfg.document), cfg, INDEX_ROOT)
    index_files = sorted(p.relative_to(root) for p in (root / folder).glob("*") if p.is_file())
    if not index_files:
        raise ValueError(f"{entry.title}: no index in {folder}, run `homerag index` first")
    return cfg, [cfg.document, *index_files]


def reference_files(root: Path, config: Path = REFERENCE_CONFIG) -> list[Path]:
    """The reference book's `book.json` and, when it is on this machine, its index folder."""
    cfg = load_experiment(root / config)
    if not (root / cfg.document).is_file():
        return [cfg.document]
    return [cfg.document, index_dir(load_book(root / cfg.document), cfg, INDEX_ROOT)]


def check_files(
    files: Iterable[Path], allowed_data: set[Path], reference: Sequence[Path]
) -> list[str]:
    """Why each file must not be deployed; empty when the list is safe.

    Under `data/` only `allowed_data` may go (the curated documents' files), and never a
    file of the reference book, even one that `allowed_data` lists by mistake."""
    problems = []
    for path in files:
        reason = refusal(path, allowed_data, reference)
        if reason:
            problems.append(f"{path.as_posix()}: {reason}")
    return problems


def refusal(path: Path, allowed_data: set[Path], reference: Sequence[Path]) -> str | None:
    """The reason `path` must not be deployed, or None: the first rule it breaks."""
    rules = (
        (
            path.is_absolute() or ".." in path.parts,
            "outside the project folder: run from it, with paths relative to it",
        ),
        (
            path.suffix.lower() in SOURCE_SUFFIXES,
            "a source document (ePub or PDF) is never deployed",
        ),
        (
            path.name.startswith(".env"),
            "secrets go in the Space's settings, never in its files",
        ),
        (
            any(path == ref or path.is_relative_to(ref) for ref in reference),
            "a file of the reference book",
        ),
        (
            path.is_relative_to(CACHE),
            "the on-disk caches also hold the reference book's answers",
        ),
        (
            path.is_relative_to(DATA) and path not in allowed_data,
            "not a curated document's book.json or index",
        ),
    )
    return next((reason for broken, reason in rules if broken), None)


def deployed_as(path: Path) -> Path:
    """Where a project file lands in the Space: `space/` files at its root."""
    return path.relative_to(SPACE) if path.is_relative_to(SPACE) else path


def attribution(documents: Sequence[tuple[DocumentEntry, ExperimentConfig]]) -> str:
    """The attribution file for the deployed documents (ADR 0010): title, author, source,
    license, what was changed, and no endorsement."""
    lines = [
        "# Third-party content",
        "",
        "This Space serves text from the openly licensed documents below.",
        "",
    ]
    for entry, cfg in documents:
        lines += [
            f"## {entry.title}",
            "",
            f"- Author: {entry.author}",
            f"- Source: {entry.url}",
            f"- License: [{entry.license}]({entry.license_url})",
            "- Changes: the text was extracted from the publisher's ePub, cleaned, split into "
            f"sections and chunks, and embedded with {cfg.embedding.model} "
            f"(`{cfg.document.as_posix()}` and its index). Images are not included.",
            "- The authors and the publisher do not endorse this demo or its answers.",
            "",
        ]
    return "\n".join(lines)


def prepare_space(
    documents_file: Path, entries: Sequence[DocumentEntry], out_dir: Path, root: Path = Path(".")
) -> list[Path]:
    """Check the Space's files and copy them into `out_dir`, which must be empty or missing.

    Returns the deployed paths, relative to `out_dir`. Raises ValueError, listing every
    problem, before anything is copied if a file must not be deployed."""
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"{out_dir} is not empty: the Space gets only the listed files")
    documents = [document_data(entry, root) for entry in entries]
    data = [path for _, files in documents for path in files]
    configs = [documents_file, *(entry.config for entry in entries)]
    files = list(dict.fromkeys([*code_files(root), *configs, *data]))
    problems = check_files(files, set(data), reference_files(root))
    if problems:
        raise ValueError("refused, nothing copied:\n" + "\n".join(problems))
    for path in files:
        (out_dir / deployed_as(path)).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / path, out_dir / deployed_as(path))
    deployed = [(entry, cfg) for entry, (cfg, _) in zip(entries, documents, strict=True)]
    (out_dir / ATTRIBUTION).write_text(attribution(deployed), encoding="utf-8")
    return [*(deployed_as(path) for path in files), ATTRIBUTION]
