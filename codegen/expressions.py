# Emissão de C para operandos, expressões e condições.
#
# Estas funções devolvem TEXTO C (uma expressão), não emitem linhas. Todos
# os handlers de comandos dependem delas:
#
#   field_ptr(ctx, expr)   -> "cob_field *"   (nome, subscrito, ref-mod,
#                             literal alfanumérico, FUNCTION REVERSE)
#   num_expr(ctx, expr)    -> "cob_num"       (qualquer valor numérico)
#   cond_expr(ctx, cond)   -> "int"           (condição C verdadeira/falsa)
#   when_condition(...)    -> "int"           (objeto de um WHEN)
#
# Parte 1 mantém e estende este arquivo.

from fractions import Fraction

from parser import ast
from semantics import DataItemInfo

from .context import Context

COMPARE_OPS = {"=": "==", "<>": "!=", "<": "<", ">": ">", "<=": "<=",
               ">=": ">="}
FIGURATIVE_CONSTANTS = {
  "ZERO": "COB_FIG_ZERO", "SPACE": "COB_FIG_SPACE",
  "HIGH-VALUE": "COB_FIG_HIGH_VALUE", "LOW-VALUE": "COB_FIG_LOW_VALUE",
  "QUOTE": "COB_FIG_QUOTE",
}
ARITHMETIC_FUNCTIONS = {"+": "cob_add", "-": "cob_sub", "*": "cob_mul",
                        "/": "cob_div", "**": "cob_pow"}
MAX_INT_LITERAL = 2 ** 63 - 1


def figurative_constant(node: ast.Figurative) -> str:
  return FIGURATIVE_CONSTANTS[node.name]


# ---------------------------------------------------------------------
# Campos
# ---------------------------------------------------------------------

def is_field_like(expr: ast.Expr) -> bool:
  # Operando que existe na memória como cob_field
  if isinstance(expr, ast.Ref):
    return True
  if isinstance(expr, ast.Literal):
    return expr.kind == "alphanumeric"
  return isinstance(expr, ast.FunctionCall)


def field_ptr(ctx: Context, expr: ast.Expr) -> str:
  # Expressão C do tipo "cob_field *". Valores calculados viram array
  # composto de um elemento, válido até o fim do bloco.
  if isinstance(expr, ast.Literal) and expr.kind == "alphanumeric":
    return "&" + ctx.literal(expr.value)

  if isinstance(expr, ast.FunctionCall):
    return function_field(ctx, expr)

  if not isinstance(expr, ast.Ref):
    raise ctx.error("operando não é um campo", expr)

  item = ctx.resolve(expr)
  pointer = "&" + item.c_name

  if len(expr.subscripts) != len(item.occurs_strides):
    if not expr.subscripts and not item.occurs_strides:
      pass
    elif not expr.subscripts:
      raise ctx.error(f"'{expr.name}' precisa de subscrito", expr)
    else:
      raise ctx.error(
        f"'{expr.name}' tem {len(item.occurs_strides)} nível(is) de "
        f"OCCURS e {len(expr.subscripts)} subscrito(s)", expr)

  for index, stride in zip(expr.subscripts, item.occurs_strides):
    value = f"cob_num_to_int({num_expr(ctx, index)})"
    pointer = f"(cob_field[1]){{cob_subscript({pointer}, {value}, {stride})}}"

  if expr.refmod is not None:
    pointer = refmod_ptr(ctx, pointer, expr.refmod)
  return pointer


def refmod_ptr(ctx: Context, pointer: str, refmod: ast.RefMod) -> str:
  start = f"cob_num_to_int({num_expr(ctx, refmod.start)})"
  if refmod.length is None:
    length = "-1"
  else:
    length = f"cob_num_to_int({num_expr(ctx, refmod.length)})"
  return f"(cob_field[1]){{cob_refmod({pointer}, {start}, {length})}}"


def function_field(ctx: Context, call: ast.FunctionCall) -> str:
  if call.name == "REVERSE" and len(call.args) == 1:
    pointer = f"(cob_field[1]){{cob_func_reverse({field_ptr(ctx, call.args[0])})}}"
    if call.refmod is not None:
      pointer = refmod_ptr(ctx, pointer, call.refmod)
    return pointer
  raise ctx.error(f"FUNCTION {call.name} não suportada", call)


# ---------------------------------------------------------------------
# Números
# ---------------------------------------------------------------------

def numeric_literal(ctx: Context, literal: ast.Literal) -> str:
  # "-3.50" -> COB_NUM(-350, 2)
  text = literal.value
  try:
    fraction = Fraction(text)
  except (ValueError, ZeroDivisionError) as error:
    raise ctx.error(f"literal numérico inválido: {text}", literal) from error
  scale = len(text.split(".")[1]) if "." in text else 0
  value = int(fraction * 10 ** scale)
  if abs(value) > MAX_INT_LITERAL:
    raise ctx.error(f"literal numérico {text} grande demais", literal)
  return f"COB_NUM({value}LL, {scale})"


def is_numeric_expr(expr: ast.Expr) -> bool:
  # Valor que só faz sentido como número (não existe como cob_field)
  return isinstance(expr, (ast.BinOp, ast.UnaryOp, ast.LengthOf)) or (
    isinstance(expr, ast.Literal) and expr.kind == "numeric")


def num_expr(ctx: Context, expr: ast.Expr) -> str:
  # Expressão C do tipo "cob_num"
  if isinstance(expr, ast.Literal):
    if expr.kind == "numeric":
      return numeric_literal(ctx, expr)
    return f"cob_num_from_field({field_ptr(ctx, expr)})"
  if isinstance(expr, ast.Ref):
    return f"cob_num_from_field({field_ptr(ctx, expr)})"
  if isinstance(expr, ast.Figurative):
    if expr.name == "ZERO":
      return "COB_NUM(0, 0)"
    raise ctx.error(f"{expr.name} não é numérico", expr)
  if isinstance(expr, ast.BinOp):
    function = ARITHMETIC_FUNCTIONS[expr.op]
    return (f"{function}({num_expr(ctx, expr.left)}, "
            f"{num_expr(ctx, expr.right)})")
  if isinstance(expr, ast.UnaryOp):
    inner = num_expr(ctx, expr.operand)
    return f"cob_neg({inner})" if expr.op == "-" else inner
  if isinstance(expr, ast.LengthOf):
    item = ctx.resolve(expr.target)
    return f"COB_NUM({item.size}, 0)"
  if isinstance(expr, ast.FunctionCall):
    name = expr.name.upper()
    if name == "LENGTH" and len(expr.args) == 1:
      arg = expr.args[0]
      if isinstance(arg, ast.Ref):
        item = ctx.resolve(arg)
        return f"COB_NUM({item.size}, 0)"
      raise ctx.error("FUNCTION LENGTH só aceita referência a um dado", expr)
    raise ctx.error(f"FUNCTION {expr.name} não é numérica", expr)
  raise ctx.error(f"expressão {type(expr).__name__} não é numérica", expr)


# ---------------------------------------------------------------------
# Condições
# ---------------------------------------------------------------------

def cond_expr(ctx: Context, cond: ast.Condition) -> str:
  # Expressão C do tipo "int"
  if isinstance(cond, ast.And):
    return f"({cond_expr(ctx, cond.left)} && {cond_expr(ctx, cond.right)})"
  if isinstance(cond, ast.Or):
    return f"({cond_expr(ctx, cond.left)} || {cond_expr(ctx, cond.right)})"
  if isinstance(cond, ast.Not):
    return f"(!{cond_expr(ctx, cond.operand)})"
  if isinstance(cond, ast.ClassCondition):
    function = {"NUMERIC": "cob_is_numeric",
                "ALPHABETIC": "cob_is_alphabetic"}[cond.class_name]
    text = f"{function}({field_ptr(ctx, cond.subject)})"
    return f"(!{text})" if cond.negated else text
  if isinstance(cond, ast.Relation):
    return relation_expr(ctx, cond)
  raise ctx.error(f"condição {type(cond).__name__} não suportada", cond)


def relation_expr(ctx: Context, rel: ast.Relation) -> str:
  op = COMPARE_OPS[rel.op]
  left, right = rel.left, rel.right

  if isinstance(left, ast.Figurative) and isinstance(right, ast.Figurative):
    raise ctx.error("comparação entre duas constantes figurativas", rel)

  if isinstance(right, ast.Figurative) and is_field_like(left):
    compare = (f"cob_cmp_fig({field_ptr(ctx, left)}, "
               f"{figurative_constant(right)})")
  elif isinstance(left, ast.Figurative) and is_field_like(right):
    compare = (f"(-cob_cmp_fig({field_ptr(ctx, right)}, "
               f"{figurative_constant(left)}))")
  elif is_field_like(left) and is_field_like(right):
    compare = f"cob_cmp({field_ptr(ctx, left)}, {field_ptr(ctx, right)})"
  elif is_field_like(left) and isinstance(right, ast.Literal):
    compare = f"cob_cmp_num({field_ptr(ctx, left)}, {num_expr(ctx, right)})"
  else:
    compare = f"cob_cmp_nums({num_expr(ctx, left)}, {num_expr(ctx, right)})"
  return f"({compare} {op} 0)"


def when_condition(ctx: Context, subject: ast.Expr | None,
                   obj) -> str:
  # Objeto de um WHEN. Com sujeito (EVALUATE x): comparação de igualdade,
  # ou o objeto parcial (LESS 18, IS NOT NUMERIC). Sem sujeito
  # (EVALUATE TRUE): o objeto já é uma condição.
  if subject is None:
    return cond_expr(ctx, obj)
  if isinstance(obj, ast.PartialRelation):
    return cond_expr(ctx, ast.Relation(subject, obj.op, obj.value,
                                       line=obj.line))
  if isinstance(obj, ast.PartialClass):
    return cond_expr(ctx, ast.ClassCondition(
      subject, obj.class_name, obj.negated, line=obj.line))
  return cond_expr(ctx, ast.Relation(subject, "=", obj, line=obj.line))
