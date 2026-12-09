import unittest

from codegen import CodegenError, Context, emit_statement
from codegen.context import c_string
from codegen.expressions import (cond_expr, field_ptr, num_expr,
                                 when_condition)
from lexer.lexer import lexer
from parser import ast, parse
from semantics import SemanticError, analyze


def fixed(lines: list[str]) -> str:
  return "".join("       " + text + "\n" for text in lines)


def make_context(*data_lines: str) -> Context:
  code = fixed([
    "IDENTIFICATION DIVISION.", "PROGRAM-ID. T.",
    "DATA DIVISION.", "WORKING-STORAGE SECTION.", *data_lines,
    "PROCEDURE DIVISION.", "P1. STOP RUN.",
  ])
  return Context(analyze(parse(lexer(code))))


def ref(name, *subscripts, refmod=None):
  return ast.Ref(name, list(subscripts), refmod)


def lit(value, kind="numeric"):
  return ast.Literal(value, kind)


DATA = ["01 N PIC 9(03).", "01 M PIC 9(03).", "01 S PIC X(10).",
        "01 T.", "   05 ROW OCCURS 5 TIMES.", "      10 CELL PIC X(4)."]


class ExpressionsTestCase(unittest.TestCase):

  def setUp(self):
    self.ctx = make_context(*DATA)

  def test_field_and_literal_pointers(self):
    self.assertEqual(field_ptr(self.ctx, ref("N")), "&F_N")
    self.assertEqual(field_ptr(self.ctx, lit("OI", "alphanumeric")), "&L_1")
    # o mesmo literal reaproveita o nome
    self.assertEqual(field_ptr(self.ctx, lit("OI", "alphanumeric")), "&L_1")
    self.assertEqual(self.ctx.literal_declarations(),
                     ['static cob_field L_1 = COB_LIT("OI");'])

  def test_subscript_and_refmod(self):
    pointer = field_ptr(self.ctx, ref("CELL", ref("N")))
    self.assertEqual(
      pointer, "(cob_field[1]){cob_subscript(&F_CELL, "
               "cob_num_to_int(cob_num_from_field(&F_N)), 4)}")
    pointer = field_ptr(self.ctx, ref(
      "S", refmod=ast.RefMod(lit("2"), lit("3"))))
    self.assertIn("cob_refmod(&F_S, cob_num_to_int(COB_NUM(2LL, 0)), "
                  "cob_num_to_int(COB_NUM(3LL, 0)))", pointer)

  def test_subscript_errors(self):
    with self.assertRaises(CodegenError):
      field_ptr(self.ctx, ref("CELL"))
    with self.assertRaises(CodegenError):
      field_ptr(self.ctx, ref("N", lit("1")))
    with self.assertRaises(SemanticError):
      field_ptr(self.ctx, ref("NOPE"))

  def test_numbers(self):
    self.assertEqual(num_expr(self.ctx, lit("-3.50")), "COB_NUM(-350LL, 2)")
    expr = ast.BinOp("+", ref("N"), ast.BinOp("*", lit("2"), ref("M")))
    self.assertEqual(
      num_expr(self.ctx, expr),
      "cob_add(cob_num_from_field(&F_N), cob_mul(COB_NUM(2LL, 0), "
      "cob_num_from_field(&F_M)))")
    self.assertEqual(num_expr(self.ctx, ast.LengthOf(ref("S"))),
                     "COB_NUM(10, 0)")

  def test_conditions(self):
    cond = ast.Relation(ref("N"), ">", lit("0"))
    self.assertEqual(cond_expr(self.ctx, cond),
                     "(cob_cmp_num(&F_N, COB_NUM(0LL, 0)) > 0)")
    cond = ast.Relation(ref("S"), "=", lit("A", "alphanumeric"))
    self.assertEqual(cond_expr(self.ctx, cond), "(cob_cmp(&F_S, &L_1) == 0)")
    cond = ast.Relation(ref("N"), "<>", ast.Figurative("ZERO"))
    self.assertEqual(cond_expr(self.ctx, cond),
                     "(cob_cmp_fig(&F_N, COB_FIG_ZERO) != 0)")
    cond = ast.Relation(ast.BinOp("+", ref("N"), lit("1")), ">=", ref("M"))
    self.assertIn("cob_cmp_nums(cob_add(", cond_expr(self.ctx, cond))
    cond = ast.And(ast.Relation(ref("N"), "=", ref("M")),
                   ast.Not(ast.ClassCondition(ref("S"), "NUMERIC")))
    self.assertEqual(
      cond_expr(self.ctx, cond),
      "((cob_cmp(&F_N, &F_M) == 0) && (!cob_is_numeric(&F_S)))")

  def test_when_conditions(self):
    subject = ref("N")
    text = when_condition(self.ctx, subject,
                          ast.PartialRelation("<", lit("18")))
    self.assertEqual(text, "(cob_cmp_num(&F_N, COB_NUM(18LL, 0)) < 0)")
    text = when_condition(self.ctx, subject, ast.PartialClass("NUMERIC", True))
    self.assertEqual(text, "(!cob_is_numeric(&F_N))")
    text = when_condition(self.ctx, subject, lit("1"))
    self.assertEqual(text, "(cob_cmp_num(&F_N, COB_NUM(1LL, 0)) == 0)")
    text = when_condition(self.ctx, None,
                          ast.Relation(ref("N"), "=", lit("1")))
    self.assertIn("cob_cmp_num", text)


class DataStatementsTestCase(unittest.TestCase):

  def setUp(self):
    self.ctx = make_context(*DATA)

  def test_move_and_compute(self):
    emit_statement(self.ctx, ast.Move(lit("1"), [ref("N")]))
    emit_statement(self.ctx, ast.Compute([ref("M")],
                                           ast.BinOp("/", ref("N"), lit("2"))))
    self.assertEqual(self.ctx.lines[-2],
                     "cob_move_num(COB_NUM(1LL, 0), &F_N);")
    self.assertIn("(void)cob_store(cob_div(",
                  self.ctx.lines[-1])

  def test_display_numeric_literal(self):
    emit_statement(self.ctx, ast.Display([lit("-3.50")]))
    self.assertEqual(self.ctx.lines[-2],
                     "cob_display_field(&L_1);")
    self.assertEqual(self.ctx.lines[-1],
                     "cob_display_newline();")

  def test_display_space(self):
    emit_statement(self.ctx, ast.Display([ast.Figurative("SPACE")]))
    self.assertEqual(self.ctx.lines,
                     ["cob_display_field(&L_1);",
                      "cob_display_newline();"])

  def test_add_giving_and_subtract(self):
    emit_statement(self.ctx, ast.Add([ref("N"), lit("2")],
                                     giving=[ref("M")]))
    emit_statement(self.ctx, ast.Subtract([lit("1")],
                                          targets=[ref("M")]))
    self.assertIn("cob_store(cob_add(", self.ctx.lines[-2])
    self.assertIn("cob_sub(cob_num_from_field(&F_M)", self.ctx.lines[-1])

  def test_display_accept_initialize(self):
    emit_statement(self.ctx, ast.Display([lit("OI", "alphanumeric"),
                                          ref("N")]))
    display_lines = list(self.ctx.lines)
    emit_statement(self.ctx, ast.Accept(ref("S")))
    emit_statement(self.ctx, ast.Initialize([ref("S")],
                                            [ast.Replacing(
                                              "ALPHANUMERIC",
                                              lit("X", "alphanumeric"))]))
    self.assertEqual(display_lines[-3],
                     "cob_display_field(&L_1);")
    self.assertEqual(display_lines[-2],
                     "cob_display_field(&F_N);")
    self.assertEqual(display_lines[-1],
                     "cob_display_newline();")
    self.assertEqual(self.ctx.lines[-1],
                     "cob_move(&L_2, &F_S);")


class ContextTestCase(unittest.TestCase):

  def test_c_string_escapes(self):
    self.assertEqual(c_string('a"b\\c?'), '"a\\"b\\\\c\\077"')
    self.assertEqual(c_string("Ç"), '"\\303\\207"')   # bytes UTF-8

  def test_block_indentation(self):
    ctx = make_context("01 A PIC 9.")
    with ctx.block("if (x) {"):
      ctx.emit("y();")
    self.assertEqual(ctx.lines, ["if (x) {", "  y();", "}"])

  def test_unhandled_statement(self):
    ctx = make_context("01 A PIC 9.")
    class UnknownStatement(ast.Node):
      pass
    with self.assertRaises(CodegenError) as caught:
      emit_statement(ctx, UnknownStatement(line=7))
    self.assertEqual(caught.exception.line, 7)


if __name__ == "__main__":
  unittest.main()
