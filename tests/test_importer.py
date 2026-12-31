import runpy
import sys
from unittest.mock import MagicMock
from zipfile import ZipFile

import pytest


HEADER = (
    "bookId,title,author,language,description,genres,"
    "coverImg,isbn,pages,rating,numRatings\n"
)

ROW = "42.Stars,Stars,Alex,English,Space,['Fantasy'],,,210,4.5,12\n"


# Isolate the importer from MySQL

@pytest.fixture
def importer(monkeypatch):

    module = MagicMock()
    monkeypatch.setitem(sys.modules, "db_maintenance", module)

    def run(path, *options):

        args = [
            "import_goodreads.py",
            "--dataset",
            str(path),
            *options
        ]

        monkeypatch.setattr(sys, "argv", args)

        runpy.run_module(
            "import_goodreads",
            run_name="__main__"
        )

    return run, module.maintenance_db


# CSV and ZIP validation

@pytest.mark.parametrize("suffix", [".csv", ".zip"])
def test_dry_run(tmp_path, importer, capsys, suffix):

    run, connect = importer

    path = tmp_path / f"sample books{suffix}"
    data = HEADER + ROW + ROW

    if suffix == ".zip":

        with ZipFile(path, "w") as archive:

            archive.writestr(
                "folder/books_1.Best_Books_Ever.csv",
                data
            )

            archive.writestr("notes.csv", "ignore")

    else:
        path.write_text(data, encoding="utf-8-sig")

    run(path)

    output = capsys.readouterr().out

    assert "CSV rows: 2" in output
    assert "Unique books: 1" in output
    assert "Duplicates removed: 1" in output

    connect.assert_not_called()


# Invalid dataset handling

@pytest.mark.parametrize("filename, data, message", [
    ("missing.csv", None, "File not found"),
    ("bad.zip", "invalid", "Cannot read"),
    ("wrong.csv", "id,title\n", "Missing columns"),
    ("empty.csv", HEADER, "no books"),
    ("short.csv", HEADER + "42,Stars\n", "Incomplete record"),
    (
        "conflict.csv",
        HEADER + ROW + ROW.replace("210", "211"),
        "Conflicting Goodreads ID"
    ),
])
def test_invalid_input(
    tmp_path, importer, capsys, filename, data, message
):

    run, connect = importer
    path = tmp_path / filename

    if data is not None:
        path.write_text(data, encoding="utf-8")

    with pytest.raises(SystemExit) as error:
        run(path, "--load")

    assert error.value.code == 2
    assert message in capsys.readouterr().err

    connect.assert_not_called()


# Database import behaviour

@pytest.mark.parametrize("existing", [False, True])
def test_load(tmp_path, importer, existing):

    run, connect = importer

    path = tmp_path / "books.csv"

    path.write_text(
        HEADER + ROW + ROW,
        encoding="utf-8"
    )

    db = connect.return_value.__enter__.return_value
    cursor = db.cursor.return_value.__enter__.return_value

    if existing:

        cursor.fetchone.return_value = (1,)

        with pytest.raises(
            SystemExit,
            match="already has data"
        ):
            run(path, "--load")

        cursor.executemany.assert_not_called()
        db.commit.assert_not_called()

    else:

        cursor.fetchone.side_effect = [(0,), (1,)]

        run(path, "--load")

        cursor.executemany.assert_called_once()

        records = cursor.executemany.call_args.args[1]

        assert len(records) == 1
        assert records[0][:3] == (42, "Stars", "Alex")

        db.commit.assert_called_once()