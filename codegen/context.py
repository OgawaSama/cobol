# Estado compartilhado da geração de C: buffer de saída, pool de literais
# e acesso à tabela de símbolos. Um Context vive durante a geração de um
# programa e é passado a todos os handlers.

from contextlib import contextmanager

from semantics import AnnotatedProgram, DataItemInfo, resolve
from parser import ast


class CodegenError(Exception):
  def __init__(self, message: str, line: int = 0):
    self.line = line
    if line:
      message = f"Linha {line}: {message}"
    super().__init__(message)


def c_string(text: str) -> str:
  # Literal C com os bytes UTF-8 do texto. Octal de 3 dígitos evita
  # ambiguidade com o caractere seguinte; "?" também vira octal para
  # não formar trigraphs.
  out = []
  for byte in text.encode("utf-8"):
    char = chr(byte)
    if char == '"':
      out.append('\\"')
    elif char == "\\":
      out.append("\\\\")
    elif 32 <= byte < 127 and char != "?":
      out.append(char)
    else:
      out.append(f"\\{byte:03o}")
  return '"' + "".join(out) + '"'


class Context:
  def __init__(self, annotated: AnnotatedProgram):
    self.annotated = annotated
    self.lines: list[str] = []
    self.level = 0
    self.literals: dict[str, str] = {}   # texto -> nome C (L_<n>)
    # Preenchidos por program.py antes de emitir cada função
    self.section: ast.Section | None = None
    self.is_subprogram = bool(annotated.using)
    self.temp_counter = 0
    self.paragraph: str | None = None   # parágrafo em emissão (EXIT PARAGRAPH)
    self.loops: list[str] = []          # PERFORM em linha: label do CYCLE

  def temp(self, prefix: str) -> str:
    # Nome C único para variáveis locais geradas (ex.: laço TIMES)
    self.temp_counter += 1
    return f"{prefix}{self.temp_counter}"

  # --- saída ----------------------------------------------------------

  def emit(self, text: str = "") -> None:
    self.lines.append("  " * self.level + text if text else "")

  @contextmanager
  def block(self, header: str, footer: str = "}"):
    # with ctx.block("if (x) {"): ...   -> abre, indenta e fecha
    self.emit(header)
    self.level += 1
    try:
      yield
    finally:
      self.level -= 1
      if footer:
        self.emit(footer)

  def text(self) -> str:
    return "\n".join(self.lines) + "\n"

  # --- literais -------------------------------------------------------

  def literal(self, value: str) -> str:
    # Nome C do cob_field estático do literal alfanumérico
    if value not in self.literals:
      self.literals[value] = f"L_{len(self.literals) + 1}"
    return self.literals[value]

  def literal_declarations(self) -> list[str]:
    return [f"static cob_field {name} = COB_LIT({c_string(value)});"
            for value, name in self.literals.items()]

  # --- símbolos -------------------------------------------------------

  def resolve(self, ref: ast.Ref) -> DataItemInfo:
    return resolve(self.annotated, ref.name, ref.line, ref.qualifiers)

  def error(self, message: str, node=None) -> CodegenError:
    return CodegenError(message, getattr(node, "line", 0))
