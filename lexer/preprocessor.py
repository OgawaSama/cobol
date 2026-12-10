# Pré-processador do formato fixo do COBOL.
#
# Colunas (1-based):
#   1-6   área de sequência (ignorada)
#   7     indicador: ' ' normal, '*' ou '/' comentário, '-' continuação,
#         'D' linha de debug (ignorada)
#   8-72  área do programa (A + B)
#   73+   área de identificação (ignorada)
#
# Produz linhas lógicas: uma linha de continuação é colada na anterior.

from dataclasses import dataclass

from .errors import IndicatorAreaError

PROGRAM_AREA_START = 7   # índice 0-based da coluna 8
PROGRAM_AREA_END = 72    # índice 0-based exclusivo (coluna 72 inclusa)


@dataclass
class SourceLine:
  number: int   # número da linha no arquivo original
  text: str     # conteúdo da área do programa (colunas 8-72)


def preprocess(code: str) -> list[SourceLine]:
  lines: list[SourceLine] = []

  for number, raw in enumerate(code.splitlines(), start=1):
    indicator = raw[6:7]
    area = raw[PROGRAM_AREA_START:PROGRAM_AREA_END]

    match indicator:
      case '' | ' ':
        lines.append(SourceLine(number, area))
      case '*' | '/':
        continue
      case 'D' | 'd':
        # [TODO] linhas de debug só valem com WITH DEBUGGING MODE
        continue
      case '-':
        _join_continuation(lines, number, area, raw)
      case _:
        raise IndicatorAreaError(
          f"indicador inválido '{indicator}' em \"{raw}\"", number, 7)

  return lines


def _join_continuation(lines: list[SourceLine], number: int, area: str,
                       raw: str) -> None:
  # Junta a linha de continuação na última linha não vazia
  previous = next((l for l in reversed(lines) if l.text.strip()), None)
  if previous is None:
    raise IndicatorAreaError(
      f"continuação sem linha anterior em \"{raw}\"", number, 7)

  rest = area.lstrip()
  if rest[:1] in ("'", '"') and _open_literal(previous.text):
    # Continuação de literal: o literal aberto vai até a coluna 72 e
    # continua logo depois da aspa da linha de continuação.
    previous.text = previous.text.ljust(
      PROGRAM_AREA_END - PROGRAM_AREA_START) + rest[1:]
  else:
    # Continuação de palavra: cola direto, sem espaço
    previous.text = previous.text.rstrip() + rest


def _open_literal(text: str) -> bool:
  # A linha anterior termina dentro de um literal ainda não fechado?
  quote = None
  index = 0
  while index < len(text):
    char = text[index]
    if quote is None:
      if char in ("'", '"'):
        quote = char
    elif char == quote:
      if text[index + 1:index + 2] == quote:
        index += 1          # aspa dobrada: continua dentro do literal
      else:
        quote = None
    index += 1
  return quote is not None
