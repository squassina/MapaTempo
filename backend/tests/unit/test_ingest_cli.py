import pytest

from mapatempo.ingest.__main__ import parse


@pytest.mark.parametrize(
    "argv",
    [
        ["desconhecida"],
        ["atlas", "--from", "2023-01-01", "--to", "2023-01-02"],
        ["ibge", "--municipality", "3550704"],
        ["open_meteo", "--from", "2023-01-01"],
        ["open_meteo", "--from", "2023-02-01", "--to", "2023-01-01"],
        ["open_meteo", "--municipality", "3550704"],
        ["open_meteo", "--from", "ontem", "--to", "2023-01-01"],
    ],
)
def test_usage_errors_exit_with_2(argv):
    with pytest.raises(SystemExit) as caught:
        parse(argv)
    assert caught.value.code == 2


def test_accepts_backfill():
    args = parse(["open_meteo", "--from", "2023-02-01", "--to", "2023-02-28", "--municipality", "3550704"])
    assert (args.start.isoformat(), args.end.isoformat(), args.municipality) == ("2023-02-01", "2023-02-28", "3550704")
