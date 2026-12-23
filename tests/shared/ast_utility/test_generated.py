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
