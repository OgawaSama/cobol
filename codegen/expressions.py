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

# Funções numéricas: nome -> (função C, tipos dos argumentos)
NUMERIC_FUNCTIONS = {
  "MOD": ("cob_func_mod", "nn"), "REM": ("cob_func_rem", "nn"),
  "INTEGER": ("cob_func_integer", "n"), "ABS": ("cob_func_abs", "n"),
  "ORD": ("cob_func_ord", "f"), "LENGTH": ("cob_func_length", "f"),
  "INTEGER-OF-DATE": ("cob_func_integer_of_date", "n"),
}


def is_numeric_function(expr: ast.Expr) -> bool:
  return isinstance(expr, ast.FunctionCall) and \
    expr.name in NUMERIC_FUNCTIONS


def function_num(ctx: Context, call: ast.FunctionCall) -> str:
  function, kinds = NUMERIC_FUNCTIONS[call.name]
  if len(call.args) != len(kinds):
    raise ctx.error(f"FUNCTION {call.name} espera {len(kinds)} "
                    f"argumento(s)", call)
  args = [num_expr(ctx, arg) if kind == "n" else field_ptr(ctx, arg)
          for arg, kind in zip(call.args, kinds)]
  return f"{function}({', '.join(args)})"


def is_field_like(expr: ast.Expr) -> bool:
  # Operando que existe na memória como cob_field
  if isinstance(expr, ast.Ref):
    return True
  if isinstance(expr, ast.Literal):
    return expr.kind == "alphanumeric"
  return isinstance(expr, ast.FunctionCall) and \
    not is_numeric_function(expr)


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
    isinstance(expr, ast.Literal) and expr.kind == "numeric") or \
    is_numeric_function(expr)


def num_expr(ctx: Context, expr: ast.Expr) -> str:
  # Expressão C do tipo "cob_num"
  if isinstance(expr, ast.Literal):
    if expr.kind == "numeric":
      return numeric_literal(ctx, expr)
    return f"cob_num_from_field({field_ptr(ctx, expr)})"
  if isinstance(expr, ast.Ref):
    return f"cob_num_from_field({field_ptr(ctx, expr)})"
  if is_numeric_function(expr):
    return function_num(ctx, expr)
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
  if isinstance(cond, ast.NameCondition):
    return condition_name_expr(ctx, cond)
  raise ctx.error(f"condição {type(cond).__name__} não suportada", cond)


def compare_item(ctx: Context, item: DataItemInfo, value: ast.Expr) -> str:
  # Resultado (-1/0/1) de comparar o item com um valor literal/figurativo
  pointer = "&" + item.c_name
  if isinstance(value, ast.Figurative):
    return f"cob_cmp_fig({pointer}, {figurative_constant(value)})"
  if isinstance(value, ast.Literal) and value.kind == "numeric":
    return f"cob_cmp_num({pointer}, {num_expr(ctx, value)})"
  return f"cob_cmp({pointer}, {field_ptr(ctx, value)})"


def condition_name_expr(ctx: Context, cond: ast.NameCondition) -> str:
  # IF NOME-DE-CONDICAO: o item pai tem um dos valores do nível 88
  info = ctx.annotated.conditions.get(cond.ref.name.upper())
  if info is None:
    raise ctx.error(f"'{cond.ref.name}' não é um nome de condição", cond)
  if info.item.occurs_strides:
    raise ctx.error("nome de condição dentro de OCCURS não suportado",
                    cond)
  tests = []
  for start, end in info.values:
    if end is None:
      tests.append(f"({compare_item(ctx, info.item, start)} == 0)")
    else:
      tests.append(f"({compare_item(ctx, info.item, start)} >= 0 && "
                   f"{compare_item(ctx, info.item, end)} <= 0)")
  return "(" + " || ".join(tests) + ")"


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
