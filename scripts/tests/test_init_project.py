"""Tests for scripts/init_project.py on a small throwaway repository."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "init_project.py"

TEMPLATE_TOML = """\
# Template variables: the values scripts/init_project.py replaces.
[project]
name = "Studybase"
slug = "studybase"
python_package = "studybase-api"
npm_scope = "@studybase"
database_name = "studybase_db"
author = "Abhinav Mishra"
licence_holder = "Abhinav Mishra"
repository = "bibymaths/studybase"
docs_url = "https://bibymaths.github.io/studybase/"
packs = "all"

[template]
remove = ["scripts/init_project.py", "TEMPLATE_ONLY.md"]
"""

FILES = {
    "README.md": "# Studybase\n\nClone https://github.com/bibymaths/studybase and read "
    "https://bibymaths.github.io/studybase/. Maintained by Abhinav Mishra.\n",
    "apps/api/pyproject.toml": '[project]\nname = "studybase-api"\n',
    "package.json": '{"name": "studybase", "dependencies": {"@studybase/ui": "0.1.0"}}\n',
    "infra/docker-compose.yml": "POSTGRES_DB: studybase_db\nurl: postgresql://db:5432/studybase_db\n",
    "LICENSE": "MIT License\n\nCopyright (c) 2026 Abhinav Mishra\n",
    "apps/api/.env.example": "# packs\nPACKS=all\n",
    "apps/api/config.py": 'class Settings:\n    packs: str = "all"\n',
    "apps/web/src/project.config.ts": (
        "export const project = {\n"
        '  name: "Studybase",\n'
        '  author: "Abhinav Mishra",\n'
        '  contactEmail: "someone@example.org",\n'
        '  photo: "/photo.png",\n'
        "  links: {\n"
        '    website: "https://example.org/me",\n'
        '    github: "https://github.com/someone",\n'
        "  },\n"
        "} as const;\n"
    ),
    "apps/web/public/photo.png": "not really a png",
    "apps/api/packs/rnaseq/__init__.py": "",
    "apps/api/packs/ptm/__init__.py": "",
    ".github/workflows/ci.yml": (
        "jobs:\n  test:\n    run: pytest\n"
        "  # >>> template-only\n  template:\n    run: python scripts/init_project.py\n"
        "  # <<< template-only\n"
    ),
    "TEMPLATE_ONLY.md": "only in the template\n",
    ".github/CODEOWNERS": "* @bibymaths\n",
    "CODE_OF_CONDUCT.md": "Contact the maintainers (@bibymaths) in private.\n",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (root / "template.toml").write_text(TEMPLATE_TOML)
    (root / "scripts").mkdir(exist_ok=True)
    shutil.copy(SCRIPT, root / "scripts" / "init_project.py")
    _git(root, "init", "-q")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "template")
    return root


ARGS = [
    "--name",
    "Acme Omics",
    "--slug",
    "acme-omics",
    "--author",
    "Ada Lovelace",
    "--email",
    "ada@acme.example",
    "--repository",
    "acme/acme-omics",
]


def run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "scripts/init_project.py", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def read(repo: Path, rel: str) -> str:
    return (repo / rel).read_text()


def test_replaces_every_variable(repo):
    proc = run(repo, *ARGS)
    assert proc.returncode == 0, proc.stderr
    readme = read(repo, "README.md")
    assert readme.startswith("# Acme Omics")
    assert "https://github.com/acme/acme-omics" in readme
    assert "https://acme.github.io/acme-omics/" in readme
    assert "Ada Lovelace" in readme
    assert 'name = "acme-omics-api"' in read(repo, "apps/api/pyproject.toml")
    pkg = read(repo, "package.json")
    assert '"name": "acme-omics"' in pkg and '"@acme-omics/ui"' in pkg
    compose = read(repo, "infra/docker-compose.yml")
    assert "POSTGRES_DB: acme_omics" in compose and "5432/acme_omics" in compose
    assert "Copyright (c) 2026 Ada Lovelace" in read(repo, "LICENSE")


def test_nothing_of_the_old_names_is_left(repo):
    assert run(repo, *ARGS).returncode == 0
    for path in repo.rglob("*"):
        if path.is_file() and ".git" not in path.parts:
            text = path.read_text()
            for old in ("Studybase", "studybase", "Abhinav", "bibymaths"):
                assert old not in text, (path, old)


def test_profile_gets_the_new_contact_and_loses_the_old_links(repo):
    assert run(repo, *ARGS).returncode == 0
    cfg = read(repo, "apps/web/src/project.config.ts")
    assert 'contactEmail: "ada@acme.example"' in cfg
    assert 'photo: ""' in cfg
    assert 'website: ""' in cfg and 'github: ""' in cfg
    assert not (repo / "apps/web/public/photo.png").exists()


def test_packs_are_set(repo):
    assert run(repo, *ARGS, "--packs", "rnaseq").returncode == 0
    assert "PACKS=rnaseq" in read(repo, "apps/api/.env.example")
    assert 'packs: str = "rnaseq"' in read(repo, "apps/api/config.py")


def test_unknown_pack_is_refused(repo):
    proc = run(repo, *ARGS, "--packs", "rnaseq,nope")
    assert proc.returncode != 0
    assert "nope" in proc.stderr
    assert _git(repo, "status", "--porcelain") == ""


def test_template_only_parts_are_removed(repo):
    assert run(repo, *ARGS).returncode == 0
    assert not (repo / "TEMPLATE_ONLY.md").exists()
    assert not (repo / "scripts/init_project.py").exists()
    ci = read(repo, ".github/workflows/ci.yml")
    assert "template" not in ci and "run: pytest" in ci
    assert not (repo / "template.toml").exists()


def test_keep_template_reruns_as_a_no_op(repo):
    assert run(repo, *ARGS, "--keep-template").returncode == 0
    toml = read(repo, "template.toml")
    assert 'slug = "acme-omics"' in toml and 'database_name = "acme_omics"' in toml
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "init")
    proc = run(repo, *ARGS, "--keep-template")
    assert proc.returncode == 0
    assert "nothing to change" in proc.stdout
    assert _git(repo, "status", "--porcelain") == ""


def test_new_values_containing_old_ones_do_not_cascade(repo):
    proc = run(repo, "--name", "Studybase Lab", "--slug", "studybase-lab", "--keep-template")
    assert proc.returncode == 0, proc.stderr
    assert 'name = "studybase-lab-api"' in read(repo, "apps/api/pyproject.toml")
    assert "POSTGRES_DB: studybase_lab" in read(repo, "infra/docker-compose.yml")
    assert read(repo, "README.md").startswith("# Studybase Lab\n")


def test_refuses_a_dirty_tree(repo):
    (repo / "README.md").write_text("edited\n")
    proc = run(repo, *ARGS)
    assert proc.returncode != 0
    assert "uncommitted" in proc.stderr
    assert read(repo, "README.md") == "edited\n"


def test_dry_run_changes_nothing(repo):
    proc = run(repo, *ARGS, "--dry-run")
    assert proc.returncode == 0
    assert "README.md" in proc.stdout
    assert _git(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize(
    "bad",
    [
        ["--slug", "Acme Omics"],
        ["--slug", "acme", "--database", "acme-db"],
        ["--slug", "acme", "--npm-scope", "acme"],
    ],
)
def test_invalid_values_are_refused(repo, bad):
    proc = run(repo, "--name", "Acme", *bad)
    assert proc.returncode != 0
    assert _git(repo, "status", "--porcelain") == ""


def test_owner_handle_follows_the_repository(repo):
    assert run(repo, *ARGS).returncode == 0
    assert read(repo, ".github/CODEOWNERS") == "* @acme\n"
    assert "(@acme)" in read(repo, "CODE_OF_CONDUCT.md")
