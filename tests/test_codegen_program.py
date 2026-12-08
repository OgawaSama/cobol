import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import cobol
import codegen_stubs
from codegen import CodegenError, compile_c, generate_c
from lexer.lexer import lexer
from parser import parse
from semantics import SemanticError, analyze
from test_codegen_base import fixed

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = ROOT / "tests" / "golden"
HAS_GCC = shutil.which("gcc") is not None


def setUpModule():
  codegen_stubs.install()


def tearDownModule():
  codegen_stubs.uninstall()


def program(data_lines: list[str], procedure_lines: list[str],
            name: str = "T", using: str = "") -> str:
  lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}.",
           "DATA DIVISION."]
  lines += data_lines
  lines.append(f"PROCEDURE DIVISION{using}.")
  return fixed(lines + procedure_lines)


def translate(source: str) -> str:
  return generate_c(analyze(parse(lexer(source))))


def run_source(source: str, stdin: str = "") -> subprocess.CompletedProcess:
  with tempfile.TemporaryDirectory() as directory:
    executable = Path(directory) / "program"
    compile_c(translate(source), executable)
    return subprocess.run([str(executable)], input=stdin, text=True,
                          capture_output=True, timeout=10)


class ProgramSkeletonTestCase(unittest.TestCase):

  def test_calcmd01_fields_match_golden(self):
    source = (ROOT / "test_programs" / "CALCMD01.cbl").read_text(
      encoding="utf-8")
    code = translate(source)
    golden = (GOLDEN_DIR / "calcmd01.c").read_text(encoding="utf-8")
    for line in ("static uint8_t mem_working[41];",
                 "static cob_field F_WRK_VALOR_MEDIO = "
                 "{mem_working + 26, 12, COB_NUMERIC, 12, 4, 0, NULL};",
                 "int main(void) {", "cob_init(1);", "init_storage();"):
      self.assertIn(line, code)
    # mesmo conjunto de funções que o C escrito à mão
    for name in ("sec_0000_PROCESSAR", "sec_0001_INSERIR_VALOR",
                 "sec_0002_CALCULAR_MEDIA", "sec_9999_FINALIZAR"):
      self.assertIn(f"static void {name}(void) {{", code)
      self.assertIn(f"static void {name}(void) {{", golden)

  def test_file_description_declarations(self):
    source = fixed([
      "IDENTIFICATION DIVISION.", "PROGRAM-ID. T.",
      "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.", "FILE-CONTROL.",
      "SELECT ARQ ASSIGN TO 'ARQ.dat' ORGANIZATION IS LINE SEQUENTIAL.",
      "DATA DIVISION.", "FILE SECTION.", "FD ARQ.", "01 REG.",
      "   05 NOME PIC X(5).",
      "PROCEDURE DIVISION.", "P1. STOP RUN."])
    code = translate(source)
    self.assertIn("static uint8_t mem_file_ARQ[5];", code)
    self.assertIn('static cob_file FILE_ARQ = {"ARQ", "ARQ.dat", '
                  '&FILE_ARQ_RECORD, NULL', code)

  def test_occurs_initialization(self):
    source = program(
      ["WORKING-STORAGE SECTION.", "01 T.", "   05 ROW OCCURS 5 TIMES.",
       "      10 CELL PIC X(4) VALUE 'ab'."],
      ["P1.", "   DISPLAY CELL(3)", "   STOP RUN."])
    self.assertIn("for (int i0 = 0; i0 < 5; i0++)", translate(source))
    if HAS_GCC:
      self.assertEqual(run_source(source).stdout, "ab  \n")


@unittest.skipUnless(HAS_GCC, "gcc não encontrado")
class FlowTestCase(unittest.TestCase):

  def test_perform_loops(self):
    source = program(
      ["WORKING-STORAGE SECTION.", "01 I PIC 9(02) VALUE 0.",
       "01 N PIC 9(02) VALUE 0.", "01 M PIC 9(02) VALUE 0."],
      ["MAIN-S SECTION.",
       "   PERFORM VARYING I FROM 1 BY 1 UNTIL I > 3",
       "      DISPLAY I", "   END-PERFORM",
       "   PERFORM 2 TIMES", "      DISPLAY 'T'", "   END-PERFORM",
       "   PERFORM SHOW-S UNTIL N = 2",
       "   PERFORM SHOW-A WITH TEST AFTER UNTIL M = 0",
       "   STOP RUN.",
       "SHOW-S SECTION.", "   COMPUTE N = N + 1", "   DISPLAY 'S'.",
       "SHOW-A SECTION.", "   DISPLAY 'A'."])
    result = run_source(source)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, "01\n02\n03\nT\nT\nS\nS\nA\n")

  def test_if_and_evaluate(self):
    source = program(
      ["WORKING-STORAGE SECTION.", "01 X PIC 9(01) VALUE 2.",
       "01 S PIC X(03) VALUE 'ABC'."],
      ["P1.",
       "   IF X = 1 DISPLAY 'ONE' ELSE DISPLAY 'NOT-ONE' END-IF",
       "   EVALUATE X WHEN 1 DISPLAY 'W1' WHEN 2 DISPLAY 'W2'",
       "      WHEN OTHER DISPLAY 'OT' END-EVALUATE",
       "   EVALUATE TRUE WHEN X > 5 DISPLAY 'BIG'",
       "      WHEN S = 'ABC' DISPLAY 'ABC' END-EVALUATE",
       "   EVALUATE X WHEN 7 DISPLAY 'SEVEN'",
       "      WHEN OTHER DISPLAY 'ELSE' END-EVALUATE",
       "   EVALUATE X WHEN OTHER DISPLAY 'ONLY' END-EVALUATE",
       "   STOP RUN."])
    result = run_source(source)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, "NOT-ONE\nW2\nABC\nELSE\nONLY\n")

  def test_go_to(self):
    source = program(
      ["WORKING-STORAGE SECTION.", "01 N PIC 9(01) VALUE 0.",
       "01 M PIC 9(01) VALUE 0."],
      ["MAIN-S SECTION.", "   PERFORM G-S", "   PERFORM H-S",
       "   DISPLAY 'DONE'", "   STOP RUN.",
       "G-S SECTION.", "G-START.", "   COMPUTE N = N + 1",
       "   IF N < 3 GO TO G-START END-IF", "   DISPLAY N",
       "   GO TO G-END", "   DISPLAY 'SKIPPED'.", "G-END. EXIT.",
       "H-S SECTION.", "   COMPUTE M = M + 1",
       "   IF M < 2 GO TO H-S END-IF", "   DISPLAY M."])
    result = run_source(source)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, "3\n2\nDONE\n")

  def test_program_without_sections(self):
    source = program(
      [], ["P0.", "   PERFORM P1 THRU P2", "   STOP RUN.",
           "P1.", "   DISPLAY 'ONE'.", "P2.", "   DISPLAY 'TWO'",
           "   PERFORM P3.", "P3.", "   DISPLAY 'THREE'."])
    result = run_source(source)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, "ONE\nTWO\nTHREE\n")

  def test_fall_through_without_sections(self):
    source = program([], ["P1.", "   DISPLAY 'ONE'.", "P2.",
                          "   DISPLAY 'TWO'."])
    self.assertEqual(run_source(source).stdout, "ONE\nTWO\n")

  def test_subprogram_call(self):
    callee = program(
      ["LINKAGE SECTION.", "01 REC.", "   05 A PIC 9(02).",
       "   05 B PIC X(03)."],
      ["S1 SECTION.", "   DISPLAY B", "   COMPUTE A = A + 1",
       "   MOVE 'XYZ' TO B", "   MOVE 7 TO RETURN-CODE", "   GOBACK.",
       "S2 SECTION.", "   DISPLAY 'NEVER'."],
      name="SUB", using=" USING REC")
    caller = program(
      ["WORKING-STORAGE SECTION.", "01 REC.",
       "   05 A PIC 9(02) VALUE 5.", "   05 B PIC X(03) VALUE 'ABC'."],
      ["M1 SECTION.", "   CALL 'SUB' USING REC", "   DISPLAY A",
       "   DISPLAY B",
       "   IF RETURN-CODE = 7 DISPLAY 'RC7' END-IF",
       "   MOVE 0 TO RETURN-CODE", "   STOP RUN."], name="MAIN")
    with tempfile.TemporaryDirectory() as directory:
      base = Path(directory)
      (base / "sub.cbl").write_text(callee, encoding="utf-8")
      (base / "main.cbl").write_text(caller, encoding="utf-8")
      status = cobol.main(["-i", str(base / "main.cbl"),
                           "-l", str(base / "sub.cbl"),
                           "-o", str(base / "main")])
      self.assertEqual(status, 0)
      result = subprocess.run([str(base / "main")], text=True,
                              capture_output=True, timeout=10)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, "ABC\n06\nXYZ\nRC7\n")

  def test_calcmd01_matches_golden_output(self):
    source = (ROOT / "test_programs" / "CALCMD01.cbl").read_text(
      encoding="utf-8")
    stdin = (GOLDEN_DIR / "calcmd01.stdin").read_text(encoding="utf-8")
    result = run_source(source, stdin)
    expected = (GOLDEN_DIR / "calcmd01.out").read_text(encoding="utf-8")
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, expected)


class FlowErrorsTestCase(unittest.TestCase):

  def test_go_to_other_section(self):
    source = program([], ["A-S SECTION.", "   GO TO B-S.",
                          "B-S SECTION.", "   STOP RUN."])
    with self.assertRaisesRegex(CodegenError, "GO TO B-S"):
      translate(source)

  def test_perform_unknown_target(self):
    source = program([], ["P1.", "   PERFORM NOWHERE", "   STOP RUN."])
    with self.assertRaisesRegex(SemanticError, "NOWHERE"):
      translate(source)

  def test_perform_paragraph_inside_sections(self):
    source = program([], ["A-S SECTION.", "   PERFORM A-P.",
                          "A-P.", "   STOP RUN."])
    with self.assertRaisesRegex(CodegenError, "A-P"):
      translate(source)


if __name__ == "__main__":
  unittest.main()
