# Impressão indentada da AST (usada por "cobol.py --ast" e nos testes).

from dataclasses import fields, is_dataclass

INDENT = "  "


def format_ast(node, level: int = 0) -> str:
  return "\n".join(_lines(node, level))


def _lines(node, level: int) -> list[str]:
  pad = INDENT * level

  if isinstance(node, list):
    lines = []
    for item in node:
      lines += _lines(item, level)
    return lines

  if not is_dataclass(node):
    return [pad + repr(node)]

  # Campos simples ficam na mesma linha; nós e listas viram filhos
  simple = []
  nested = []
  for f in fields(node):
    if f.name == "line":
      continue
    value = getattr(node, f.name)
    if value is None or value == [] or value is False:
      continue
    if is_dataclass(value) or isinstance(value, list):
      nested.append((f.name, value))
    else:
      simple.append(f"{f.name}={value!r}")

  header = f"{pad}{type(node).__name__}"
  if simple:
    header += "(" + ", ".join(simple) + ")"
  if node.line:
    header += f"  @{node.line}"

  lines = [header]
  for name, value in nested:
    lines.append(f"{pad}{INDENT}{name}:")
    lines += _lines(value, level + 2)
  return lines
