import io

import pytest

from csv_analyzer.utils.loader import CSVLoadError, load_csv


def test_comma_separated():
    loaded = load_csv(b"name,age\nAnna,30\nPau,25\n")
    assert loaded.separator == ","
    assert list(loaded.df.columns) == ["name", "age"]
    assert len(loaded.df) == 2


def test_semicolon_separated_with_decimal_commas_in_text():
    loaded = load_csv("city;price\nGirona;1,5\nReus;2,0\n".encode())
    assert loaded.separator == ";"
    assert list(loaded.df.columns) == ["city", "price"]


def test_tab_separated():
    loaded = load_csv(b"a\tb\n1\t2\n")
    assert loaded.separator == "\t"


def test_windows_excel_encoding_keeps_accents():
    loaded = load_csv("nom;població\nJoan;Lleida\nMaría;Cádiz\n".encode("cp1252"))
    assert loaded.encoding == "cp1252"
    assert "població" in loaded.df.columns
    assert loaded.df.loc[1, "població"] == "Cádiz"


def test_utf8_bom_is_not_part_of_first_column_name():
    loaded = load_csv("﻿id,value\n1,2\n".encode("utf-8"))
    assert loaded.df.columns[0] == "id"


def test_single_column_file():
    loaded = load_csv(b"value\n1\n2\n3\n")
    assert list(loaded.df.columns) == ["value"]
    assert len(loaded.df) == 3


def test_file_like_object():
    loaded = load_csv(io.BytesIO(b"x,y\n1,2\n"))
    assert len(loaded.df) == 1


def test_path(tmp_path):
    path = tmp_path / "data.csv"
    path.write_bytes(b"x;y\n1;2\n")
    assert load_csv(path).separator == ";"


@pytest.mark.parametrize("content, message", [
    (b"", "empty"),
    (b"   \n\n", "empty"),
    (b"a,b\n", "no data rows"),
])
def test_unusable_files_raise_clear_errors(content, message):
    with pytest.raises(CSVLoadError, match=message):
        load_csv(content)


def test_missing_path():
    with pytest.raises(CSVLoadError, match="not found"):
        load_csv("does/not/exist.csv")


def test_gzip_file():
    import gzip
    loaded = load_csv(gzip.compress(b"a;b\n1;2\n3;4\n"))
    assert loaded.separator == ";"
    assert len(loaded.df) == 2


def test_gzip_bomb_is_rejected():
    import gzip
    bomb = gzip.compress(b"a,b\n" + b"1,2\n" * 10_000)  # small compressed, 40 KB decompressed
    assert len(bomb) < 1000
    with pytest.raises(CSVLoadError, match="larger than"):
        load_csv(bomb, max_bytes=1000)


def test_the_size_limit_can_be_raised():
    big = b"a,b\n" + b"1,2\n" * 10_000
    with pytest.raises(CSVLoadError):
        load_csv(big, max_bytes=1000)
    assert load_csv(big, max_bytes=100_000).df.shape == (10_000, 2)


def test_damaged_gzip():
    with pytest.raises(CSVLoadError, match="damaged"):
        load_csv(b"\x1f\x8b" + b"not really gzip")
