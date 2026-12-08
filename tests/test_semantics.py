import unittest
from pathlib import Path

from lexer.lexer import lexer
from parser import parse
from semantics import SemanticError, analyze
from semantics.picture import PictureError, parse_picture

PROGRAMS_DIR = Path(__file__).resolve().parent.parent / "test_programs"


def fixed(lines: list[str]) -> str:
  return "".join("       " + text + "\n" for text in lines)


def analyze_source(*data_lines: str, decimal_comma=False):
  code = fixed([
    "IDENTIFICATION DIVISION.",
    "PROGRAM-ID. TESTE.",
    *(["ENVIRONMENT DIVISION.", "CONFIGURATION SECTION.",
       "SPECIAL-NAMES. DECIMAL-POINT IS COMMA."] if decimal_comma else []),
    "DATA DIVISION.",
    "WORKING-STORAGE SECTION.",
    *data_lines,
    "PROCEDURE DIVISION.",
    "P1. STOP RUN.",
  ])
  return analyze(parse(lexer(code)))


class PictureTestCase(unittest.TestCase):

  def test_numeric(self):
    pic = parse_picture("9(06)V99")
    self.assertEqual((pic.category, pic.size, pic.digits, pic.scale),
                     ("numeric", 8, 8, 2))
    pic = parse_picture("S9(4)")
    self.assertEqual((pic.size, pic.signed), (4, True))

  def test_alphanumeric(self):
    pic = parse_picture("X(30)")
    self.assertEqual((pic.category, pic.size), ("alphanumeric", 30))

  def test_edited_with_decimal_comma(self):
    pic = parse_picture("ZZZ.ZZZ.ZZZ,ZZ", decimal_comma=True)
    self.assertEqual(pic.category, "numeric_edited")
    self.assertEqual((pic.size, pic.digits, pic.scale), (14, 11, 2))
    self.assertEqual(pic.edit_mask, "ZZZ.ZZZ.ZZZ,ZZ")

  def test_edited_with_decimal_point(self):
    pic = parse_picture("ZZ,ZZ9.99")
    self.assertEqual((pic.size, pic.digits, pic.scale), (9, 7, 2))

  def test_invalid(self):
    with self.assertRaises(PictureError):
      parse_picture("9(")
    with self.assertRaises(PictureError):
      parse_picture("Q")


class LayoutTestCase(unittest.TestCase):

  def test_undefined_reference_reports_line(self):
    code = fixed([
      "IDENTIFICATION DIVISION.", "PROGRAM-ID. TESTE.",
      "DATA DIVISION.", "WORKING-STORAGE SECTION.", "01 A PIC 9.",
      "PROCEDURE DIVISION.", "P1. MOVE NOPE TO A."])
    with self.assertRaises(SemanticError) as ctx:
      analyze(parse(lexer(code)))
    self.assertGreater(ctx.exception.line, 0)

  def test_subscript_count_reports_line(self):
    code = fixed([
      "IDENTIFICATION DIVISION.", "PROGRAM-ID. TESTE.",
      "DATA DIVISION.", "WORKING-STORAGE SECTION.",
      "01 TAB.", "   05 ROW OCCURS 3 TIMES.",
      "      10 CELL PIC X.",
      "PROCEDURE DIVISION.", "P1. MOVE 'A' TO CELL."])
    with self.assertRaises(SemanticError) as ctx:
      analyze(parse(lexer(code)))
    self.assertGreater(ctx.exception.line, 0)

  def test_sequential_offsets_and_groups(self):
    annotated = analyze_source(
      "01 A PIC 9(03).",
      "01 REG.",
      "   05 NOME PIC X(10).",
      "   05 DT.",
      "      10 DIA PIC 99.",
      "      10 FILLER PIC X VALUE '/'.",
      "      10 MES PIC 99.",
      "77 SOLTO PIC 9.")
    a, reg, solto = annotated.roots[:3]
    self.assertEqual((a.offset, a.size), (0, 3))
    self.assertEqual((reg.offset, reg.size, reg.category), (3, 15, "group"))
    dia, filler, mes = annotated.lookup("DIA")[0], \
      reg.children[1].children[1], annotated.lookup("MES")[0]
    self.assertEqual(dia.offset, 13)
    self.assertIsNone(filler.name)
    self.assertEqual(mes.offset, 16)
    self.assertEqual(solto.offset, 18)
    self.assertEqual(annotated.area_sizes["working"], 19)

  def test_occurs_and_duplicate_names(self):
    annotated = analyze_source(
      "01 TAB.",
      "   05 TAB OCCURS 10 TIMES.",
      "      10 NOME PIC X(30).",
      "      10 FONE PIC X(15).")
    outer, inner = annotated.lookup("TAB")
    self.assertEqual(outer.size, 450)
    self.assertEqual((inner.size, inner.occurs, inner.total_size),
                     (45, 10, 450))
    nome = annotated.lookup("NOME")[0]
    self.assertEqual(nome.occurs_strides, [45])
    self.assertNotEqual(outer.c_name, inner.c_name)

  def test_c_names_are_unique(self):
    annotated = analyze_source("01 R.", "   05 FILLER PIC X.",
                               "   05 FILLER PIC X.")
    names = [i.c_name for i in annotated.all_items if i.name is None]
    self.assertEqual(len(set(names)), 2)

  def test_edited_item_uses_decimal_comma(self):
    annotated = analyze_source("01 M PIC ZZZ.ZZ9,99.", decimal_comma=True)
    item = annotated.lookup("M")[0]
    self.assertEqual((item.category, item.size, item.scale),
                     ("numeric_edited", 10, 2))

  def test_return_code_exists(self):
    annotated = analyze_source("01 A PIC 9.")
    rc = annotated.lookup("RETURN-CODE")[0]
    self.assertTrue(rc.external)
    self.assertEqual(rc.c_name, "cob_return_code")

  def test_bad_pic_reports_line(self):
    with self.assertRaises(SemanticError) as ctx:
      analyze_source("01 A PIC 9(.")
    self.assertEqual(ctx.exception.line, 5)


class ProgramsLayoutTestCase(unittest.TestCase):

  def load(self, name: str):
    path = PROGRAMS_DIR / name
    return analyze(parse(lexer(path.read_text(encoding="utf-8"), path)))

  def test_calcmd01(self):
    annotated = self.load("CALCMD01.cbl")
    medio = annotated.lookup("WRK-VALOR-MEDIO")[0]
    self.assertEqual((medio.offset, medio.size, medio.scale), (26, 12, 4))
    self.assertEqual(annotated.area_sizes["working"], 41)
    self.assertIn("0000-PROCESSAR", annotated.sections)
    self.assertEqual(annotated.paragraphs["0000-END"][0], "0000-PROCESSAR")

  def test_files_and_records(self):
    annotated = self.load("CAD0004A.cbl")
    file = annotated.files["ARQUIVO-CADASTRO"]
    self.assertEqual(file.path, "CADASTRO.dat")
    self.assertEqual(file.record.name, "REGISTRO-CADASTRO")
    self.assertEqual(annotated.area_sizes[file.area], 47)
    self.assertIn("0001-PROCESSAR", annotated.paragraphs)

  def test_all_programs_without_copybooks(self):
    for name in ["BUSCA01A.cbl", "CAD0004A.cbl", "CAD0005A.cbl",
                 "CAIXAREG.cbl", "CALCMD01.cbl"]:
      with self.subTest(program=name):
        self.assertGreater(len(self.load(name).all_items), 1)


if __name__ == "__main__":
  unittest.main()
