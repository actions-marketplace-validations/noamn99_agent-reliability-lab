from arl.compare import diff, json_type, strict_equal


def test_booleans_are_not_numbers():
    assert not strict_equal(True, 1)
    assert not strict_equal(1, True)
    assert not strict_equal(False, 0)
    assert strict_equal(True, True)


def test_integers_equal_floats_numerically():
    assert strict_equal(10, 10.0)
    assert not strict_equal(10, 10.5)


def test_strings_are_not_numbers_or_null():
    assert not strict_equal("42", 42)
    assert not strict_equal("null", None)
    assert not strict_equal("{}", {})


def test_nested_structures():
    assert strict_equal({"a": [1, {"b": None}]}, {"a": [1, {"b": None}]})
    assert not strict_equal({"a": [1, {"b": None}]}, {"a": [1, {"b": "null"}]})
    assert not strict_equal({"a": 1}, {"a": 1, "b": 2})
    assert not strict_equal([1, 2], [1, 2, 3])


def test_diff_reports_path_and_types():
    out = diff({"tree": {"name": "a"}}, {"tree": '{"name": "a"}'})
    assert out == [r'$.tree: expected object {"name": "a"}, received string "{\"name\": \"a\"}"']


def test_diff_reports_missing_keys():
    out = diff({"a": 1}, {"a": 1, "b": 2})
    assert out == ["$.b: expected missing <missing>, received integer 2"]


def test_diff_quotes_unusual_keys():
    out = diff({"a.b": 1}, {"a.b": "1"})
    assert out[0].startswith('$["a.b"]')


def test_json_type():
    assert json_type(True) == "boolean"
    assert json_type(1) == "integer"
    assert json_type(1.5) == "number"
    assert json_type(None) == "null"
