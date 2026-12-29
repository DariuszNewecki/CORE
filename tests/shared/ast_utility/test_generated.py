from __future__ import annotations

import ast

from shared.ast_utility import find_definition_line


# ID: 004b4be2-9dd7-472b-ae79-35de993efc5e
def test_find_definition_line():
    source = "import os\n@decorator\ndef my_func():\n    pass\n"
    tree = ast.parse(source)
    func_node = tree.body[1]
    source_lines = source.splitlines()

    result = find_definition_line(func_node, source_lines)

    assert result == 3


from shared.ast_utility import SymbolIdResult


# ID: 6947fed9-3e00-4742-9212-498e698c78cc
def test_SymbolIdResult():
    result = SymbolIdResult(
        has_id=True, uuid="abc-123", id_tag_line_num=42, definition_line_num=7
    )

    assert result.has_id is True
    assert result.uuid == "abc-123"
    assert result.id_tag_line_num == 42
    assert result.definition_line_num == 7


from unittest.mock import patch

from shared.ast_utility import find_symbol_id_and_def_line


# ID: a4fd677e-75c3-4ef1-8bcd-8aa6af67f384
def test_find_symbol_id_and_def_line():
    import ast

    source = [
        "# ID: 123e4567-e89b-12d3-a456-426614174000",
        "def foo():",
        "    pass",
    ]
    node = ast.parse("\n".join(source)).body[0]

    with patch("shared.ast_utility.find_definition_line", return_value=2):
        result = find_symbol_id_and_def_line(node, source)

    assert result.has_id is True
    assert result.uuid == "123e4567-e89b-12d3-a456-426614174000"
    assert result.id_tag_line_num == 1
    assert result.definition_line_num == 2


from shared.ast_utility import is_symbol_id_tag


# ID: 89f18def-a2cc-4315-bce1-38a07f9a5796
def test_is_symbol_id_tag():
    assert is_symbol_id_tag("# ID: 123e4567-e89b-12d3-a456-426614174000") is True
    assert is_symbol_id_tag("  # ID: ABCDEF12-3456-7890-ABCD-EF1234567890  ") is True
    assert is_symbol_id_tag("# regular comment") is False
    assert is_symbol_id_tag("x = 1  # ID: 1234") is False


from shared.ast_utility import find_orphan_id_lines


# ID: eda29681-a3ef-4acb-9578-d6f40b17d238
def test_find_orphan_id_lines():
    source = (
        "# ID: 1\n"
        "def attached_func():\n"
        "    pass\n"
        "# ID: 2\n"
        "\n"
        "def other():\n"
        "    pass\n"
        "# ID: 3\n"
        "class MyClass:\n"
        "    pass\n"
        "# ID: 4\n"
        "async def async_fn():\n"
        "    pass\n"
    )

    result = find_orphan_id_lines(source)

    assert result == [(4, "# ID: 2")]


from shared.ast_utility import ShadowedSymbol


# ID: 5525c897-bef9-4f01-b721-1a2eb1cb5bd2
def test_ShadowedSymbol():
    symbol = ShadowedSymbol(name="my_func", definition_line=10, orphan_line=2)

    assert symbol.name == "my_func"
    assert symbol.definition_line == 10
    assert symbol.orphan_line == 2


# ID: 839515c9-2a5c-454a-b388-18b50293551e
def test_find_orphan_shadowed_symbols():
    from shared.ast_utility import find_orphan_shadowed_symbols

    source = "# ID: orphan-anchor\ndef public_symbol():\n    return 1\n"

    with patch(
        "shared.ast_utility.find_orphan_id_lines",
        return_value=[(1, "orphan-anchor")],
    ):
        result = find_orphan_shadowed_symbols(source)

    assert len(result) == 1
    assert result[0].name == "public_symbol"
    assert result[0].definition_line == 2


from shared.ast_utility import extract_docstring


# ID: 4aab1004-0b8a-4097-bb84-2cc677c53722
def test_extract_docstring():
    code = '''
"""Module docstring."""

# ID: 2f1c5ecb-a54b-4d83-96ae-4f5f22e23615
def sample():
    """Function docstring."""
    pass
'''
    module = ast.parse(code)
    assert extract_docstring(module) == "Module docstring."

    func = module.body[1]
    assert isinstance(func, ast.FunctionDef)
    assert extract_docstring(func) == "Function docstring."

    # Non-supported node returns None
    expr = ast.Expr(value=ast.Constant(value="not a docstring owner"))
    assert extract_docstring(expr) is None


from shared.ast_utility import extract_base_classes


# ID: 9a7c113b-6191-41f6-ad58-64a814e2c889
def test_extract_base_classes():
    source = "class Child(Base, module.Other):\n    pass\n"
    tree = ast.parse(source)
    class_node = tree.body[0]
    assert isinstance(class_node, ast.ClassDef)

    result = extract_base_classes(class_node)

    assert result == ["Base", "module.Other"]


from shared.ast_utility import extract_parameters


# ID: 2b4fc682-7769-473a-b21a-0239492b03ae
def test_extract_parameters():
    source = "def add(x, y, z=10):\n    return x + y + z\n"
    tree = ast.parse(source)
    func_node = tree.body[0]
    assert isinstance(func_node, ast.FunctionDef)

    result = extract_parameters(func_node)

    assert result == ["x", "y", "z"]


from shared.ast_utility import FunctionCallVisitor


# ID: ae90c87f-9b56-4010-9c71-a903f09b05a0
def test_FunctionCallVisitor():
    source = """
foo()
a.bar(1, 2)
foo()
"""
    tree = ast.parse(source)

    visitor = FunctionCallVisitor()
    visitor.visit(tree)

    assert visitor.calls == ["foo", "bar", "foo"]


# ID: ec66ee84-107f-4e52-8cc3-68486e55c93e
def test_FunctionCallVisitor_visit_Call():
    visitor = FunctionCallVisitor()

    code = "foo(1, 2)\nobj.bar(3)\n"
    tree = ast.parse(code)

    call_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert len(call_nodes) == 2

    for node in call_nodes:
        visitor.visit_Call(node)

    assert visitor.calls == ["foo", "bar"]


from shared.ast_utility import parse_metadata_comment


# ID: 85643d17-e727-4623-9742-c287e5f6f538
def test_parse_metadata_comment():
    source_lines = [
        "# CAPABILITY: domain.key",
        "def foo(): pass",
    ]
    node = ast.parse("def foo(): pass").body[0]
    node.lineno = 2
    node.col_offset = 0
    node.end_lineno = 2
    result = parse_metadata_comment(node, source_lines)
    assert result == {"capability": "domain.key"}


import hashlib

from shared.ast_utility import calculate_structural_hash


# ID: a1eb26b2-befa-405b-af31-609940f0520c
def test_calculate_structural_hash():
    code_one = ast.parse("def add(a, b):\n    '''Docstring one.'''\n    return a + b\n")
    code_two = ast.parse(
        "def   add(a,   b):\n    '''Different docstring.'''\n\n    return a+b\n"
    )

    hash_one = calculate_structural_hash(code_one)
    hash_two = calculate_structural_hash(code_two)

    assert isinstance(hash_one, str)
    assert len(hash_one) == 64
    assert hash_one == hash_two

    expected = hashlib.sha256(b"defadd(a,b):returna+b").hexdigest()
    assert hash_one == expected


from shared.ast_utility import normalize_ast


# ID: 1b4d26ef-9a35-4aa1-9a02-a9d724896f8b
def test_normalize_ast():
    # Function with a docstring, string constant, and variable names
    source = "def foo(x, y):\n    'this is a docstring'\n    z = x + y\n    return z\n"
    tree = ast.parse(source)

    result = normalize_ast(tree)

    # Docstrings/string constants are erased
    assert "'this is a docstring'" not in result
    assert "''" in result

    # The assigned variable name is normalized to v0
    assert "v0" in result
    assert "name='z'" not in result

    # Deterministic: same input yields identical result
    assert result == normalize_ast(ast.parse(source))

    # Original node is not mutated (deep copy inside)
    assert any(isinstance(n, ast.Name) and n.id == "z" for n in ast.walk(tree))


from types import SimpleNamespace

from shared.ast_utility import find_untagged_public_symbols


# ID: cc0cfe2c-1eef-4d0d-9912-f6da12cba587
def test_find_untagged_public_symbols():
    source = (
        "def public_func():\n"
        "    pass\n"
        "\n"
        "def _private_func():\n"
        "    pass\n"
        "\n"
        "class PublicClass:\n"
        "    def method(self):\n"
        "        pass\n"
    )

    # ID: a0c66649-9fb1-4a34-bea0-53e3d5aee534
    def fake_find_symbol_id_and_def_line(node, lines):
        if getattr(node, "name", "") == "public_func":
            return SimpleNamespace(has_id=False, definition_line_num=1)
        if getattr(node, "name", "") == "method":
            return SimpleNamespace(has_id=False, definition_line_num=8)
        if getattr(node, "name", "") == "PublicClass":
            return SimpleNamespace(has_id=True, definition_line_num=7)
        return SimpleNamespace(has_id=True, definition_line_num=0)

    with patch(
        "shared.ast_utility.find_symbol_id_and_def_line",
        side_effect=fake_find_symbol_id_and_def_line,
    ):
        result = find_untagged_public_symbols(source)

    assert result == [
        ("public_func", 1),
        ("PublicClass.method", 8),
    ]


from shared.ast_utility import insert_id_tag


# ID: e2d2525e-de23-49bb-8d41-30948329c536
def test_insert_id_tag():
    lines = [
        "def foo():",
        "    return 1",
        "    def bar():",
        "        return 2",
    ]

    with patch("shared.ast_utility.uuid.uuid4", return_value="test-uuid"):
        insert_id_tag(lines, 3)

    assert len(lines) == 5
    assert lines[2] == "    # ID: test-uuid"
    assert lines[3] == "    def bar():"
    assert lines[0] == "def foo():"
    assert lines[1] == "    return 1"
