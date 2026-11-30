"""The hosted demo's files, on a synthetic project: what goes, what is refused, what is copied."""

import tomllib
from pathlib import Path

import pytest

from homerag.config import load_documents
from homerag.demo.deploy import ATTRIBUTION, check_files, prepare_space, reference_files
from tests.conftest import documents_entry, write

DOCUMENTS = Path("configs/documents.yaml")
ALLOWED = {Path("data/processed/curated/book.json"), Path("data/index/curated/fixed-1/chunks.json")}
REFERENCE = [Path("data/processed/book.json"), Path("data/index/reference/fixed-1")]


def prepare(root: Path, out_dir: Path) -> list[Path]:
    return prepare_space(DOCUMENTS, load_documents(root / DOCUMENTS), out_dir, root)


def test_the_code_and_a_curated_document_pass_the_check() -> None:
    files = [Path("src/homerag/qa.py"), Path("configs/documents.yaml"), *ALLOWED]

    assert check_files(files, ALLOWED, REFERENCE) == []


@pytest.mark.parametrize(
    "path",
    [
        "data/raw/reference.epub",
        "notes/book.pdf",
        "data/cache/llm/answer.json",
        "data/cache/embeddings/question.npy",
        "data/processed/book.json",
        "data/index/reference/fixed-1/vectors.npy",
        "data/processed/blocks_clean.txt",
        "data/corpus/other.txt",
        ".env",
        "configs/.env.production",
        "../configs/documents.yaml",
        str(Path("configs/documents.yaml").resolve()),
    ],
)
def test_the_check_refuses_anything_else(path: str) -> None:
    problems = check_files([Path(path)], ALLOWED, REFERENCE)

    assert len(problems) == 1
    assert problems[0].startswith(Path(path).as_posix())


def test_the_reference_book_is_refused_even_when_it_is_listed_as_allowed() -> None:
    reference_index = Path("data/index/reference/fixed-1/chunks.json")

    problems = check_files([reference_index], {reference_index}, REFERENCE)

    assert problems == [f"{reference_index.as_posix()}: a file of the reference book"]


def test_reference_files_are_its_book_and_its_index(space_project: Path) -> None:
    files = reference_files(space_project)

    assert files[0] == Path("data/processed/book.json")
    assert files[1].parent == Path("data/index/reference")


def test_prepare_space_copies_only_the_listed_files(space_project: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "space"

    files = prepare(space_project, out_dir)

    copied = {p.relative_to(out_dir) for p in out_dir.rglob("*") if p.is_file()}
    assert copied == set(files)
    assert Path("src/homerag/prompts/answer_v1.md") in copied
    assert Path("data/processed/curated/book.json") in copied
    assert {p.parent.parent for p in copied if p.name == "vectors.npy"} == {
        Path("data/index/curated")
    }
    assert {Path("README.md"), Path("app.py")} <= copied  # the Space's own files, at its root
    assert not any(p.is_relative_to("space") for p in copied)
    assert not any("__pycache__" in p.parts for p in copied)
    assert {p for p in copied if p.is_relative_to("data")} == {
        p for p in files if p.is_relative_to("data")
    }


def test_prepare_space_writes_the_attribution(space_project: Path, tmp_path: Path) -> None:
    prepare(space_project, tmp_path / "space")

    text = (tmp_path / "space" / ATTRIBUTION).read_text(encoding="utf-8")
    assert "## Curated Book" in text
    assert "https://creativecommons.org/licenses/by/4.0/" in text
    assert "do not endorse" in text


def test_prepare_space_refuses_the_reference_book_and_copies_nothing(
    space_project: Path, tmp_path: Path
) -> None:
    baseline = "configs/experiments/baseline.yaml"
    write(
        space_project / DOCUMENTS,
        f"documents:\n  - {documents_entry()}\n"
        f"  - {documents_entry(Path(baseline)).replace('Curated Book', 'Reference')}\n",
    )

    with pytest.raises(ValueError, match="a file of the reference book"):
        prepare(space_project, tmp_path / "space")
    assert not (tmp_path / "space").exists()


def test_prepare_space_needs_an_empty_folder(space_project: Path, tmp_path: Path) -> None:
    write(tmp_path / "space" / "old.txt", "left over")

    with pytest.raises(ValueError, match="not empty"):
        prepare(space_project, tmp_path / "space")


def test_prepare_space_needs_the_documents_index(space_project: Path, tmp_path: Path) -> None:
    for path in (space_project / "data/index/curated").rglob("*"):
        if path.is_file():
            path.unlink()

    with pytest.raises(ValueError, match="run `homerag index` first"):
        prepare(space_project, tmp_path / "space")


def test_space_requirements_pin_the_locked_versions() -> None:
    """space/requirements.txt is `uv export` of uv.lock: regenerate it when the lock changes
    (the command is at the top of the file)."""
    locked: dict[str, set[str]] = {}  # torch is locked once per platform
    for package in tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))["package"]:
        locked.setdefault(package["name"], set()).add(package["version"])
    pinned = [
        line.split(";")[0].strip().split("==")
        for line in Path("space/requirements.txt").read_text(encoding="utf-8").splitlines()
        if "==" in line and not line.startswith(("#", " "))
    ]

    assert pinned
    stale = {name: version for name, version in pinned if version not in locked.get(name, set())}
    assert stale == {}, "run the uv export command at the top of space/requirements.txt"


def test_space_requirements_leave_torch_to_zerogpu() -> None:
    """ZeroGPU's image brings torch and refuses a `torch==` line it does not support, such as a
    `+cpu` build (ADR 0014, update): the export leaves torch out."""
    names = [
        line.split("==")[0]
        for line in Path("space/requirements.txt").read_text(encoding="utf-8").splitlines()
        if "==" in line and not line.startswith(("#", " "))
    ]

    assert "torch" not in names
