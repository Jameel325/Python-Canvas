"""Suggested fixes are correct, valid Python."""

from __future__ import annotations

from python_canvas.errors import fixes


def test_joining_text_becomes_an_f_string():
    fixed, others = fixes.concat_to_fstring('    print("You have " + tries + " tries left")', column=10)
    assert fixed == 'print(f"You have {tries} tries left")'
    assert others == ["tries"]


def test_f_string_keeps_braces_in_text_and_picks_a_safe_quote():
    fixed, _ = fixes.concat_to_fstring("label = 'Say \"hi\" {now} ' + name")
    assert fixed == "label = f'Say \"hi\" {{now}} {name}'"


def test_no_f_string_when_nothing_is_text():
    assert fixes.concat_to_fstring("total = a + b") is None


def test_small_fixes():
    assert fixes.add_colon("if x == 3") == "if x == 3:"
    assert fixes.add_colon("while running  # keep going") == "while running:  # keep going"
    assert fixes.close_brackets("print(max([1, 2]") == "print(max([1, 2]))"
    assert fixes.double_equals("if x = 5:") == "if x == 5:"
    assert fixes.double_equals("if x <= 5 and y = 2:") == "if x <= 5 and y == 2:"
    assert fixes.range_loop("for i in 5:") == "for i in range(5):"
    assert fixes.straighten_quotes("print(\u201chello\u201d)") == 'print("hello")'
    assert fixes.print_call('print "hello"') == 'print("hello")'
    assert fixes.replace_word("pritn(pritn_count)", "pritn", "print", column=0) == "print(pritn_count)"


def test_invalid_suggestions_are_dropped():
    assert fixes.checked("print(") is None
    assert fixes.checked("    x = 1") == "x = 1"
    assert fixes.checked("else:") == "else:"
