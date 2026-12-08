from enum import Enum
from pathlib import Path


class TokenType(Enum):
    # Tipos de token que o analisador léxico reconhece
    RESERVED_KEYWORD = 1
    UNSUPPORTED_KEYWORD = 2
    NUMERIC_LITERAL = 3
    ALFANUMERIC_LITERAL = 4
    IDENTIFIER = 5
    SPECIAL_CHARACTER = 6
    LOGICAL_OPERATOR = 7
    PIC_STRING = 8


class Token:
    def __init__(self, type: TokenType, value: str, line: int = 0,
                 column: int = 0):
        # value: texto normalizado (maiúsculas), exceto literais
        #   alfanuméricos, que guardam o conteúdo sem as aspas.
        # line/column: posição no arquivo-fonte (1-based)
        self.type = type
        self.value = value
        self.line = line
        self.column = column

    def __eq__(self, other):
        return (isinstance(other, Token) and self.type == other.type
                and self.value == other.value)

    def __repr__(self):
        return (f"Token(type={self.type}, value='{self.value}', "
                f"line={self.line}, column={self.column})\n")


def _load_word_list(file_name: str) -> list[str]:
    # As listas ficam ao lado deste arquivo, independente do cwd
    path = Path(__file__).parent / file_name
    with open(path, encoding="utf-8") as file:
        return [line.strip().upper() for line in file if line.strip()]


RESERVED_KEYWORDS = frozenset(_load_word_list("reserved_keywords.list"))

# Palavras reservadas têm precedência: uma palavra presente nas duas
# listas é tratada como suportada.
UNSUPPORTED_KEYWORDS = frozenset(
    _load_word_list("unsupported_keywords.list")) - RESERVED_KEYWORDS


def _alternation(words) -> str:
    # Ordena da maior para a menor para o regex preferir o match mais longo
    ordered = sorted(words, key=len, reverse=True)
    return r"\b(?:" + "|".join(ordered) + r")\b"


# Expressões regulares de cada tipo de token. O scanner em lexer.py não
# depende delas; ficam como especificação de cada token (e são usadas em
# tests/test_token_regex.py).
TokenRegex = {
    TokenType.RESERVED_KEYWORD: _alternation(RESERVED_KEYWORDS),
    TokenType.UNSUPPORTED_KEYWORD: _alternation(UNSUPPORTED_KEYWORDS),
    TokenType.NUMERIC_LITERAL: r'[+-]?\d+(?:\.\d+)?',
    TokenType.ALFANUMERIC_LITERAL: r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""",
    TokenType.IDENTIFIER: r'[A-Z0-9](?:[A-Z0-9_-]{0,28}[A-Z0-9])?',
    TokenType.SPECIAL_CHARACTER: r'[.,;():]',
    TokenType.LOGICAL_OPERATOR: r'>=|<=|\*\*|[+\-=\*\/><]',
    TokenType.PIC_STRING:
        r'[+-]?[9ZAXSVNDBRCP*(),/]+(?:\.[9ZAXSVNDBRCP*(),/]+)*'
}
