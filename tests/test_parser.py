import unittest
from pathlib import Path

from lexer.lexer import THIRD_PARTY_COPYBOOKS, find_copybook, lexer
from parser import ParseError, ast, parse

PROGRAMS_DIR = Path(__file__).resolve().parent.parent / "test_programs"
COPYBOOKS_DIR = THIRD_PARTY_COPYBOOKS


def fixed(lines: list[str]) -> str:
  return "".join("       " + text + "\n" for text in lines)


def parse_procedure(*statements: str) -> list[ast.Statement]:
  # Monta um programa mínimo e devolve os comandos do primeiro parágrafo
  code = fixed([
    "IDENTIFICATION DIVISION.",
    "PROGRAM-ID. TESTE.",
    "DATA DIVISION.",
    "WORKING-STORAGE SECTION.",
    "01 A PIC 9(02).",
    "PROCEDURE DIVISION.",
    "P1.",
    *statements,
  ])
  program = parse(lexer(code))
  return program.paragraphs[0].statements


class ParserStatementsTestCase(unittest.TestCase):

  def test_data_division_hierarchy(self):
    code = fixed([
      "IDENTIFICATION DIVISION.",
      "PROGRAM-ID. TESTE.",
      "ENVIRONMENT DIVISION.",
      "CONFIGURATION SECTION.",
      "SPECIAL-NAMES.",
      "    DECIMAL-POINT IS COMMA.",
      "INPUT-OUTPUT SECTION.",
      "FILE-CONTROL.",
      "    SELECT ARQ ASSIGN TO 'DADOS.dat'",
      "        ORGANIZATION IS LINE SEQUENTIAL.",
      "DATA DIVISION.",
      "FILE SECTION.",
      "FD ARQ.",
      "01 REG.",
      "   05 CAMPO PIC X(10) VALUE SPACES.",
      "WORKING-STORAGE SECTION.",
      "01 TAB.",
      "   05 LINHA OCCURS 10 TIMES.",
      "      10 NOME PIC X(30).",
      "      10 FILLER PIC X VALUE '/'.",
      "   05 TOTAL PIC S9(4) COMP VALUE -1.",
      "77 SOLTO PIC 9.",
    ])
    program = parse(lexer(code))
    self.assertTrue(program.decimal_comma)
    self.assertEqual(program.selects[0].path, "DADOS.dat")
    self.assertEqual(program.selects[0].organization, "LINE SEQUENTIAL")
    self.assertEqual(program.file_descriptions[0].records[0].name, "REG")
    tab, solto = program.working_storage
    self.assertEqual(solto.level, 77)
    linha, total = tab.children
    self.assertEqual(linha.occurs, 10)
    self.assertEqual([c.name for c in linha.children], ["NOME", None])
    self.assertEqual(total.usage, "COMP")
    self.assertEqual(total.value, ast.Literal("-1", "numeric"))

  def test_if_closed_by_end_perform(self):
    statements = parse_procedure(
      "PERFORM VARYING A FROM 1 BY 1 UNTIL A > 5",
      "   IF A EQUAL 2",
      "      DISPLAY 'DOIS'",
      "   ELSE",
      "      CONTINUE",
      "END-PERFORM",
      "DISPLAY 'FIM'.",
    )
    self.assertEqual(len(statements), 2)
    perform = statements[0]
    self.assertIsInstance(perform.body[0], ast.If)
    self.assertIsInstance(perform.body[0].else_branch[0], ast.Continue)
    self.assertEqual(perform.varying.var.name, "A")

  def test_relations_and_parentheses(self):
    (stmt,) = parse_procedure(
      "IF (A > 1) OR (A NOT EQUAL 3) AND A GREATER THAN OR EQUAL 2",
      "   CONTINUE.",
    )
    condition = stmt.condition
    self.assertIsInstance(condition, ast.Or)
    self.assertEqual(condition.left.op, ">")
    self.assertIsInstance(condition.right, ast.And)
    self.assertEqual(condition.right.left.op, "<>")
    self.assertEqual(condition.right.right.op, ">=")

  def test_parenthesized_arithmetic_in_condition(self):
    (stmt,) = parse_procedure("IF (A + 1) * 2 > 4 CONTINUE END-IF.")
    self.assertIsInstance(stmt.condition.left, ast.BinOp)
    self.assertEqual(stmt.condition.left.op, "*")

  def test_class_condition(self):
    (stmt,) = parse_procedure("IF A IS NOT NUMERIC CONTINUE.")
    self.assertEqual(stmt.condition, ast.ClassCondition(
      ast.Ref("A"), "NUMERIC", True))

  def test_evaluate_partial_objects(self):
    (stmt,) = parse_procedure(
      "EVALUATE A",
      "WHEN ZEROS DISPLAY 'Z'",
      "WHEN LESS 18 DISPLAY 'M'",
      "WHEN IS NOT NUMERIC DISPLAY 'N'",
      "WHEN 1 WHEN 2 DISPLAY '12'",
      "WHEN OTHER CONTINUE",
      "END-EVALUATE.",
    )
    objects = [w.objects for w in stmt.whens]
    self.assertEqual(objects[0], [ast.Figurative("ZERO")])
    self.assertEqual(objects[1], [ast.PartialRelation(
      "<", ast.Literal("18", "numeric"))])
    self.assertEqual(objects[2], [ast.PartialClass("NUMERIC", True)])
    self.assertEqual(len(objects[3]), 2)
    self.assertIsInstance(stmt.other[0], ast.Continue)

  def test_compute_precedence(self):
    (stmt,) = parse_procedure("COMPUTE A = 1 + 2 * 3 ** 2.")
    expr = stmt.expr
    self.assertEqual(expr.op, "+")
    self.assertEqual(expr.right.op, "*")
    self.assertEqual(expr.right.right.op, "**")

  def test_refs_subscript_and_refmod(self):
    (stmt,) = parse_procedure("MOVE A(2:1) TO A A (A) A(A)(1:2).")
    self.assertEqual(stmt.source.refmod.length,
                     ast.Literal("1", "numeric"))
    plain, subscripted, both = stmt.targets
    self.assertEqual(subscripted.subscripts, [ast.Ref("A")])
    self.assertIsNotNone(both.refmod)
    self.assertEqual(both.subscripts, [ast.Ref("A")])

  def test_read_open_and_misc(self):
    statements = parse_procedure(
      "OPEN INPUT ARQ EXTEND SAIDA",
      "READ ARQ INTO A",
      "   AT END MOVE 'S' TO A",
      "   NOT AT END ADD 1 TO A",
      "END-READ",
      "DISPLAY 'X' WITH NO ADVANCING",
      "INITIALIZE A REPLACING ALPHANUMERIC BY SPACES NUMERIC BY ZEROES",
      "INSPECT FUNCTION REVERSE(A) TALLYING A FOR LEADING SPACES",
      "SUBTRACT LENGTH OF A FROM A",
      "CALL 'PROG' USING A",
      "GO TO P1",
      "PERFORM P1 UNTIL A = 1",
      "GOBACK.",
    )
    kinds = [type(s).__name__ for s in statements]
    self.assertEqual(kinds, ["Open", "Read", "Display", "Initialize",
                             "Inspect", "Subtract", "Call", "GoTo",
                             "Perform", "Goback"])
    self.assertEqual([f.mode for f in statements[0].files],
                     ["INPUT", "EXTEND"])
    self.assertEqual(len(statements[1].at_end), 1)
    self.assertEqual(len(statements[1].not_at_end), 1)
    self.assertTrue(statements[2].no_advancing)
    self.assertEqual(statements[8].target, "P1")

  def test_sections_and_paragraphs(self):
    code = fixed([
      "IDENTIFICATION DIVISION.",
      "PROGRAM-ID. TESTE.",
      "PROCEDURE DIVISION.",
      "0000-INICIO SECTION.",
      "    PERFORM 0001-FIM.",
      "0000-END. EXIT.",
      "0001-FIM SECTION.",
      "    STOP RUN.",
    ])
    program = parse(lexer(code))
    self.assertEqual([s.name for s in program.sections],
                     ["0000-INICIO", "0001-FIM"])
    first = program.sections[0]
    self.assertEqual([p.name for p in first.paragraphs], [None, "0000-END"])
    self.assertIsInstance(first.paragraphs[1].statements[0], ast.Exit)

  def test_syntax_error_has_position(self):
    with self.assertRaises(ParseError) as ctx:
      parse_procedure("MOVE A B.")
    self.assertEqual(ctx.exception.token.line, 8)


class ParserProgramsTestCase(unittest.TestCase):
  # Os programas de test_programs/ devem ser analisados sem erro

  def parse_file(self, name: str) -> ast.Program:
    path = PROGRAMS_DIR / name
    code = path.read_text(encoding="utf-8")
    return parse(lexer(code, path))

  def test_programs_without_copybooks(self):
    for name in ["BUSCA01A.cbl", "CAD0004A.cbl", "CAD0005A.cbl",
                 "CAIXAREG.cbl", "CALCMD01.cbl"]:
      with self.subTest(program=name):
        program = self.parse_file(name)
        self.assertEqual(program.program_id, name[:-4])

  @unittest.skipUnless(find_copybook("COPY002A", [COPYBOOKS_DIR]),
                       "submodule third_party/codigo_fonte_cobol não inicializado")
  def test_cad0002a(self):
    self.assertEqual(self.parse_file("CAD0002A.cbl").program_id,
                     "CAD0002A")

  @unittest.skipUnless(find_copybook("COD001A", [COPYBOOKS_DIR]),
                       "submodule third_party/codigo_fonte_cobol não inicializado")
  def test_prog024a(self):
    self.assertEqual(self.parse_file("PROG024A.cbl").program_id,
                     "PROG024A")


if __name__ == "__main__":
  unittest.main()
