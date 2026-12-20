"""The small Python tokenizer used for syntax colours and indentation."""

from __future__ import annotations

from python_canvas.core import syntax


def kinds(line: str, state: int = 0) -> list[tuple[str, str]]:
    tokens, _ = syntax.tokenize(line, state)
    return [(line[start : start + length], kind) for start, length, kind in tokens]


def test_keywords_builtins_strings_and_numbers():
    result = kinds('print("Too low!", 10)')
    assert ("print", syntax.BUILTIN) in result
    assert ('"Too low!"', syntax.STRING) in result
    assert ("10", syntax.NUMBER) in result
    assert kinds("while tries > 0:")[0] == ("while", syntax.KEYWORD)


def test_comment_runs_to_the_end_but_not_inside_strings():
    assert kinds("x = 1  # note")[-1] == ("# note", syntax.COMMENT)
    assert all(kind != syntax.COMMENT for _, kind in kinds('s = "# not a comment"'))


def test_def_and_class_names():
    assert ("greet", syntax.DEFINITION) in kinds("def greet(name):")
    assert ("Player", syntax.DEFINITION) in kinds("class Player:")


def test_f_string_braces():
    result = kinds('print(f"You have {tries} tries left")')
    assert ("{", syntax.BRACE) in result and ("}", syntax.BRACE) in result
    assert ("tries", syntax.NAME) in result


def test_triple_quoted_strings_continue_on_the_next_line():
    tokens, state = syntax.tokenize('text = """first line')
    assert state != syntax.NORMAL
    tokens, state = syntax.tokenize("still inside", state)
    assert tokens == [(0, len("still inside"), syntax.STRING)]
    tokens, state = syntax.tokenize('end""" + x', state)
    assert state == syntax.NORMAL
    assert (0, 6, syntax.STRING) in tokens


def test_attribute_names_are_not_coloured_as_builtins():
    assert ("list", syntax.NAME) in kinds("x.list")


def test_indentation_helpers():
    assert syntax.code_part("if x:  # check").rstrip() == "if x:"
    assert syntax.open_bracket_balance("total = add(1,") == 1
    assert syntax.open_bracket_balance('print("(")') == 0
    assert syntax.ends_block("    return result")
    assert syntax.ends_block("break")
    assert not syntax.ends_block("returned = 5")
