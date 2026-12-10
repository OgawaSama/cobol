# Analisador léxico de COBOL (formato fixo).
#
# Fluxo: preprocess() gera as linhas lógicas (área 8-72, continuações
# coladas) -> scan_line() quebra cada linha em tokens -> expand_copies()
# substitui "COPY nome." pelos tokens do copybook.

import re
from pathlib import Path

from .errors import (CopybookNotFoundError, TokenizationError,
                     UnterminatedLiteralError)
from .preprocessor import PROGRAM_AREA_START, SourceLine, preprocess
from .tokens import (RESERVED_KEYWORDS, UNSUPPORTED_KEYWORDS, Token,
                     TokenType)

# Regex ancoradas usadas pelo scanner, testadas nesta ordem
SPACE = re.compile(r'\s+')
INLINE_COMMENT = re.compile(r'\*>.*')
LITERAL = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""")
OPEN_LITERAL = re.compile(r"""['"]""")
DECIMAL = re.compile(r'\d+\.\d+(?![A-Za-z0-9_-])')
WORD = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?')
OPERATOR = re.compile(r'>=|<=|\*\*|[+\-*/=<>]')
SPECIAL = re.compile(r'[.,;():]')
PIC_BODY = re.compile(r'\S+')

COPYBOOK_EXTENSIONS = ("", ".cpy", ".CPY", ".cbl", ".CBL", ".cob")


def lexer(code: str, source_path: str | Path | None = None,
          copybook_dirs: list[str | Path] | None = None) -> list[Token]:
  # Função principal: devolve a lista de tokens do programa.
  # source_path e copybook_dirs servem para localizar os copybooks.
  tokens: list[Token] = []
  for source_line in preprocess(code):
    tokens.extend(scan_line(source_line))

  search_dirs = _copybook_search_dirs(source_path, copybook_dirs)
  return expand_copies(tokens, search_dirs)


def scan_line(source_line: SourceLine) -> list[Token]:
  text = source_line.text
  tokens: list[Token] = []
  pos = 0
  expecting_pic = False

  while pos < len(text):
    column = PROGRAM_AREA_START + 1 + pos

    def make(type: TokenType, value: str) -> Token:
      return Token(type, value, source_line.number, column)

    match = SPACE.match(text, pos)
    if match:
      pos = match.end()
      continue

    if INLINE_COMMENT.match(text, pos):
      break

    if expecting_pic:
      expecting_pic = False
      match = WORD.match(text, pos)
      if match and match.group(0).upper() == "IS":
        # PIC IS 9(02): o IS é opcional
        tokens.append(make(TokenType.RESERVED_KEYWORD, "IS"))
        pos = match.end()
        expecting_pic = True
        continue
      body = PIC_BODY.match(text, pos).group(0)
      # O ponto final não faz parte da máscara
      if body.endswith("."):
        body = body[:-1]
      tokens.append(make(TokenType.PIC_STRING, body.upper()))
      pos += len(body)
      continue

    match = LITERAL.match(text, pos)
    if match:
      quote = match.group(0)[0]
      content = match.group(0)[1:-1].replace(quote * 2, quote)
      tokens.append(make(TokenType.ALFANUMERIC_LITERAL, content))
      pos = match.end()
      continue

    if OPEN_LITERAL.match(text, pos):
      raise UnterminatedLiteralError(
        f"literal sem aspas de fechamento: {text[pos:].rstrip()}",
        source_line.number, column)

    match = DECIMAL.match(text, pos)
    if match:
      tokens.append(make(TokenType.NUMERIC_LITERAL, match.group(0)))
      pos = match.end()
      continue

    match = WORD.match(text, pos)
    if match:
      word = match.group(0).upper()
      tokens.append(make(classify_word(word), word))
      pos = match.end()
      expecting_pic = word in ("PIC", "PICTURE")
      continue

    match = OPERATOR.match(text, pos) or SPECIAL.match(text, pos)
    if match:
      type = (TokenType.LOGICAL_OPERATOR if OPERATOR.match(text, pos)
              else TokenType.SPECIAL_CHARACTER)
      tokens.append(make(type, match.group(0)))
      pos = match.end()
      continue

    raise TokenizationError(f"caractere inesperado '{text[pos]}'",
                            source_line.number, column)

  return tokens


def classify_word(word: str) -> TokenType:
  if word in RESERVED_KEYWORDS:
    return TokenType.RESERVED_KEYWORD
  if word in UNSUPPORTED_KEYWORDS:
    return TokenType.UNSUPPORTED_KEYWORD
  if word.isdigit():
    return TokenType.NUMERIC_LITERAL
  return TokenType.IDENTIFIER


def expand_copies(tokens: list[Token], search_dirs: list[Path],
                  depth: int = 0) -> list[Token]:
  # Troca "COPY nome [.]" pelos tokens do copybook (recursivo)
  if depth > 10:
    raise TokenizationError("COPY aninhado demais (possível ciclo)")

  result: list[Token] = []
  i = 0
  while i < len(tokens):
    token = tokens[i]
    if not (token.type == TokenType.RESERVED_KEYWORD
            and token.value == "COPY"):
      result.append(token)
      i += 1
      continue

    if i + 1 >= len(tokens):
      raise TokenizationError("COPY sem nome", token.line, token.column)
    name = tokens[i + 1].value
    path = find_copybook(name, search_dirs)
    if path is None:
      searched = ", ".join(str(d) for d in search_dirs)
      raise CopybookNotFoundError(
        f"copybook '{name}' não encontrado (procurado em: {searched})",
        token.line, token.column)

    i += 2
    if i < len(tokens) and tokens[i].value == ".":
      i += 1

    with open(path, encoding="utf-8") as file:
      copied: list[Token] = []
      for source_line in preprocess(file.read()):
        copied.extend(scan_line(source_line))
    result.extend(expand_copies(copied, search_dirs, depth + 1))

  return result


# Copybooks originais do COBOL Dicas, vindos do submodule (se inicializado)
THIRD_PARTY_COPYBOOKS = (Path(__file__).resolve().parent.parent /
                         "third_party" / "codigo_fonte_cobol")


def find_copybook(name: str, search_dirs: list[Path]) -> Path | None:
  for directory in search_dirs:
    for extension in COPYBOOK_EXTENSIONS:
      candidate = directory / f"{name}{extension}"
      if candidate.is_file():
        return candidate
  return None


def _copybook_search_dirs(source_path, copybook_dirs) -> list[Path]:
  dirs: list[Path] = []
  if source_path is not None:
    source_dir = Path(source_path).resolve().parent
    dirs += [source_dir, source_dir / "copybooks"]
  else:
    dirs += [Path.cwd(), Path.cwd() / "copybooks"]
  dirs += [Path(d) for d in (copybook_dirs or [])]
  dirs.append(THIRD_PARTY_COPYBOOKS)
  return dirs
