import re

from rainfall_runoff.cli import main


def test_validate_config_ok(synthetic_config_path, capsys):
    assert main(["validate-config", str(synthetic_config_path)]) == 0
    assert "OK case_id=synthetic-estuary" in capsys.readouterr().out


def test_validate_config_reports_pending(repo_root, capsys):
    assert main(["validate-config", str(repo_root / "configs" / "guanabara.example.yaml")]) == 0
    assert "pending decisions" in capsys.readouterr().out


def test_validate_config_invalid(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("case_id: x\n")
    assert main(["validate-config", str(bad)]) == 1


def test_storage_command(synthetic_config_path, capsys):
    assert main(["storage", str(synthetic_config_path)]) == 0
    assert "total" in capsys.readouterr().out


def test_storage_command_without_budget_fails_cleanly(tmp_path, capsys):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(
        "case_id: t\nregion: {}\nterrain: {max_native_pixel_size_m: 10}\nforcing: {}\n"
        "model: {}\nreferences: {library_path: r}\npaths: {raw: a, processed: b, runs: c}\n"
    )
    assert main(["storage", str(cfg)]) == 1
    assert "no storage budget" in capsys.readouterr().err


def test_core_package_is_case_independent(repo_root):
    patterns = [
        re.compile(r"guanabara|baía|baia de|rio de janeiro|niter[oó]i|sirgas", re.IGNORECASE),
        re.compile(r"\b(INEA|CEDAE|IBGE|ANADEM)\b"),
        re.compile(r"EPSG:?\s*3198\d|\b3198\d\b"),
        re.compile(r"-2[23]\.\d+.{0,20}-4[234]\.\d+|-4[234]\.\d+.{0,20}-2[23]\.\d+"),
    ]
    hits = [
        f"{p.relative_to(repo_root)}: {pat.pattern}"
        for p in (repo_root / "src").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
        for pat in patterns
        if pat.search(p.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert hits == []
