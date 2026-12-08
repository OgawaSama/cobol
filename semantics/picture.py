# Interpretação de cláusulas PICTURE.
#
# Suporta: X, A, 9, S, V, e máscaras de edição com Z, *, B, 0, /, +, -,
# CR, DB, $ e os separadores "." e ",". Repetições como 9(05) são
# expandidas. Com DECIMAL-POINT IS COMMA, "," é a vírgula decimal e "."
# é só separador. [TODO] inserção flutuante (++++, $$$$) e P.

import re
from dataclasses import dataclass
from typing import Optional

ALPHANUMERIC = "alphanumeric"
NUMERIC = "numeric"
NUMERIC_EDITED = "numeric_edited"


class PictureError(Exception):
  pass


@dataclass
class Picture:
  category: str
  size: int                       # bytes de armazenamento
  digits: int = 0                 # posições de dígito
  scale: int = 0                  # posições de dígito após a vírgula
  signed: bool = False
  edit_mask: Optional[str] = None  # máscara expandida (só se editada)


def expand(text: str) -> list[str]:
  # "9(03)V99" -> ["9","9","9","V","9","9"]; CR e DB são um símbolo só
  symbols: list[str] = []
  text = text.upper()
  i = 0
  while i < len(text):
    char = text[i]
    if text[i:i + 2] in ("CR", "DB"):
      symbols.append(text[i:i + 2])
      i += 2
    elif char == "(":
      match = re.match(r"\((\d+)\)", text[i:])
      if not match or not symbols:
        raise PictureError(f"repetição inválida em PIC {text}")
      symbols += [symbols[-1]] * (int(match.group(1)) - 1)
      i += match.end()
    elif char in "XA9SVPZ*B0/+-$.,":
      symbols.append(char)
      i += 1
    else:
      raise PictureError(f"caractere '{char}' inválido em PIC {text}")
  return symbols


def parse_picture(text: str, decimal_comma: bool = False) -> Picture:
  symbols = expand(text)
  if not symbols:
    raise PictureError("PIC vazia")
  if "P" in symbols:
    raise PictureError("símbolo P não suportado")

  point = "," if decimal_comma else "."   # vírgula decimal
  has_text = any(s in ("X", "A") for s in symbols)
  # Qualquer símbolo de edição (inclusive "." e ",") torna a PIC editada
  has_edit = any(s in ("Z", "*", "B", "0", "/", "$", "+", "-", ".", ",",
                       "CR", "DB") for s in symbols)

  if has_text:
    if any(s in ("S", "V") for s in symbols):
      raise PictureError(f"PIC {text} mistura texto e numérico")
    return Picture(ALPHANUMERIC, len(symbols))

  if not has_edit:
    # Numérica simples: 9, S e V. S e V não ocupam byte.
    digits = symbols.count("9")
    scale = 0
    if "V" in symbols:
      scale = symbols[symbols.index("V") + 1:].count("9")
    return Picture(NUMERIC, digits, digits, scale, "S" in symbols)

  # Numérica editada: cada símbolo ocupa um byte (CR/DB ocupam dois)
  size = 0
  digits = 0
  scale = 0
  seen_point = False
  for symbol in symbols:
    if symbol in ("CR", "DB"):
      size += 2
    elif symbol == "V":
      seen_point = True            # V não ocupa byte
    elif symbol == "S":
      pass
    else:
      size += 1
      if symbol == point:
        seen_point = True
      elif symbol in ("9", "Z", "*"):
        digits += 1
        if seen_point:
          scale += 1
  mask = "".join(s for s in symbols if s not in ("V", "S"))
  signed = any(s in ("+", "-", "CR", "DB") for s in symbols)
  return Picture(NUMERIC_EDITED, size, digits, scale, signed, mask)
