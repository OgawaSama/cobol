import tempfile
import unittest
from pathlib import Path

from lexer.errors import (CopybookNotFoundError, IndicatorAreaError,
                          UnterminatedLiteralError)
from lexer.lexer import lexer
from lexer.tokens import TokenType as T


def line(text: str) -> str:
  # Monta uma linha no formato fixo: 6 colunas de sequência + indicador
  return "       " + text + "\n"


def values(code: str) -> list[tuple[str, str]]:
  return [(t.type.name, t.value) for t in lexer(code)]


class LexerTestCase(unittest.TestCase):

  def test_literal_is_not_greedy(self):
    tokens = values(line("DISPLAY '* 'TAB-CODIGO(WRK-IND1) ' | '"))
    self.assertEqual(tokens, [
      ("RESERVED_KEYWORD", "DISPLAY"),
      ("ALFANUMERIC_LITERAL", "* "),
      ("IDENTIFIER", "TAB-CODIGO"),
      ("SPECIAL_CHARACTER", "("),
      ("IDENTIFIER", "WRK-IND1"),
      ("SPECIAL_CHARACTER", ")"),
      ("ALFANUMERIC_LITERAL", " | "),
    ])

  def test_literal_keeps_case_and_doubled_quotes(self):
    tokens = lexer(line("DISPLAY 'It''s ok' \"Ola\""))
    self.assertEqual(tokens[1].value, "It's ok")
    self.assertEqual(tokens[2].value, "Ola")

  def test_unterminated_literal(self):
    with self.assertRaises(UnterminatedLiteralError):
      lexer(line("DISPLAY 'sem fim"))

  def test_pic_string_is_one_token(self):
    tokens = values(line("05 WRK-COD PIC 9(02) VALUE ZEROS."))
    self.assertIn(("PIC_STRING", "9(02)"), tokens)
    self.assertIn(("RESERVED_KEYWORD", "ZEROS"), tokens)
    self.assertEqual(tokens[-1], ("SPECIAL_CHARACTER", "."))

  def test_edited_pic_keeps_inner_points(self):
    tokens = values(line("01 M PIC ZZZ.ZZZ.ZZZ,ZZ."))
    self.assertEqual(tokens[-2:], [("PIC_STRING", "ZZZ.ZZZ.ZZZ,ZZ"),
                                   ("SPECIAL_CHARACTER", ".")])

  def test_pic_is_and_signed(self):
    tokens = values(line("01 R PIC IS S9(4) COMP VALUE ZERO."))
    self.assertIn(("PIC_STRING", "S9(4)"), tokens)
    self.assertIn(("RESERVED_KEYWORD", "COMP"), tokens)

  def test_no_pic_string_outside_pic(self):
    tokens = values(line("COMPUTE X = (A + B) / C"))
    self.assertNotIn("PIC_STRING", [t for t, _ in tokens])
    self.assertIn(("IDENTIFIER", "A"), tokens)
    self.assertIn(("IDENTIFIER", "B"), tokens)

  def test_refmod_colon(self):
    tokens = values(line("MOVE WRK-NOME(WRK-IND2:1) TO X"))
    self.assertIn(("SPECIAL_CHARACTER", ":"), tokens)

  def test_compound_operators(self):
    tokens = values(line("IF A >= 10 AND B <= 2 COMPUTE C = D ** 2"))
    ops = [v for t, v in tokens if t == "LOGICAL_OPERATOR"]
    self.assertEqual(ops, [">=", "<=", "=", "**"])

  def test_numbers_and_paragraph_names(self):
    tokens = values(line("0000-PROCESSAR SECTION. ADD 1.5 TO X."))
    self.assertEqual(tokens[0], ("IDENTIFIER", "0000-PROCESSAR"))
    self.assertIn(("NUMERIC_LITERAL", "1.5"), tokens)
    tokens = values(line("MOVE 10 TO X."))
    self.assertIn(("NUMERIC_LITERAL", "10"), tokens)
    self.assertEqual(tokens[-1], ("SPECIAL_CHARACTER", "."))

  def test_keywords_used_by_programs_are_supported(self):
    # COPY fica de fora: é consumido pelo pré-processamento
    words = ("EXIT CALL COMP CONTINUE USING ZEROES SPACES GOBACK "
             "EXTEND INSPECT TALLYING LEADING REPLACING FUNCTION LENGTH "
             "NUMERIC ALPHANUMERIC LINKAGE END-PERFORM VARYING")
    for word in words.split():
      with self.subTest(word=word):
        self.assertEqual(lexer(line(word))[0].type, T.RESERVED_KEYWORD)
    self.assertEqual(lexer(line("RETURN-CODE"))[0].type, T.IDENTIFIER)

  def test_comments_and_ignored_areas(self):
    code = ("000100* comentario inteiro\n"
            "      / outra pagina\n"
            "       MOVE A TO B *> comentario no fim\n"
            + "       DISPLAY X".ljust(72) + "IGNORADO\n")
    tokens = values(code)
    self.assertEqual([v for _, v in tokens],
                     ["MOVE", "A", "TO", "B", "DISPLAY", "X"])

  def test_invalid_indicator(self):
    with self.assertRaises(IndicatorAreaError) as ctx:
      lexer("<<<<<<< HEAD\n")
    self.assertEqual(ctx.exception.line, 1)

  def test_literal_continuation(self):
    first = "       DISPLAY 'AB"
    first = first + " " * (72 - len(first))
    code = first + "\n      -    'CD'.\n"
    tokens = lexer(code)
    self.assertEqual(tokens[1].value, "AB" + " " * 54 + "CD")
    self.assertEqual(tokens[2].value, ".")

  def test_token_positions(self):
    tokens = lexer("\n" + line("MOVE  A TO B"))
    self.assertEqual((tokens[0].line, tokens[0].column), (2, 8))
    self.assertEqual((tokens[1].line, tokens[1].column), (2, 14))

  def test_copy_is_expanded(self):
    with tempfile.TemporaryDirectory() as directory:
      Path(directory, "REG.cpy").write_text(
        line("01 REG-A PIC X(10)."), encoding="utf-8")
      source = Path(directory, "PROG.cbl")
      tokens = lexer(line("COPY REG.") + line("01 B PIC 9."), source)
    self.assertEqual([t.value for t in tokens][:3], ["01", "REG-A", "PIC"])
    self.assertNotIn("COPY", [t.value for t in tokens])

  def test_missing_copybook(self):
    with tempfile.TemporaryDirectory() as directory:
      source = Path(directory, "PROG.cbl")
      with self.assertRaises(CopybookNotFoundError) as ctx:
        lexer("\n" + line("COPY NADA."), source)
    self.assertEqual(ctx.exception.line, 2)


if __name__ == "__main__":
  unittest.main()
