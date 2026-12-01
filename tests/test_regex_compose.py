from poe2macro.regex_compose import contains, toggle


def test_add_and_join():
    text = toggle("", "생명력")
    text = toggle(text, "화염저항")
    text = toggle(text, "속도")
    assert text == "생명력|화염저항|속도"


def test_remove_middle():
    assert toggle("a|b|c", "b") == "a|c"


def test_pattern_with_pipe_toggles_as_unit():
    text = toggle("x", "a|b")
    assert text == "x|a|b"
    assert contains(text, "a|b")
    assert toggle(text, "a|b") == "x"


def test_normalizes_empty_parts_and_spaces():
    assert toggle(" a || b |", "c") == "a|b|c"


def test_add_does_not_remove():
    from poe2macro.regex_compose import add

    assert add("a|b", "b") == "a|b"
    assert add("a", "b") == "a|b"
    assert add("", "x\\+[2-9]\\d") == "x\\+[2-9]\\d"


def test_empty_pattern_noop():
    assert toggle("a|b", "  ") == "a|b"
    assert not contains("a|b", "")
