from typer.testing import CliRunner

from skufinder.cli import app


def test_help_smoke():
    result = CliRunner().invoke(app, ["--help"], terminal_width=160)

    assert result.exit_code == 0
    assert "Find cost-effective Azure Spot VM sizes" in result.stdout
    assert "spot" in result.stdout


def test_spot_help_smoke():
    result = CliRunner().invoke(app, ["spot", "--help"], terminal_width=160)

    assert result.exit_code == 0
    assert "--min-vcpus" in result.stdout
    assert "--max-price-us" in result.stdout
    assert "Maximum Spot" in result.stdout


def test_spot_help_exposes_windows_flag():
    result = CliRunner().invoke(app, ["spot", "--help"], terminal_width=160)

    assert result.exit_code == 0
    assert "--windows" in result.stdout
