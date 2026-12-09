# Handlers dos comandos de DADOS. Dona: Parte 1.
#
# Nós a implementar (veja parser/ast.py), cada um com @handles(...):
#   Move, Add, Subtract, Compute, Initialize, Display, Accept
#
# Convenções (ver tests/golden/calcmd01.c):
#   DISPLAY a b  ->  cob_display_field(a); cob_display_field(b);
#                    cob_display_newline();     (sem o newline se
#                    no_advancing). Numérico literal em DISPLAY precisa de
#                    um cob_field temporário ou de cob_move_num.
#   COMPUTE x = e ->  (void)cob_store(<num_expr(e)>, <field_ptr(x)>);
#                    (um store por destino)
#   MOVE lit TO x ->  cob_move(&L_n, x)  |  cob_move_num(COB_NUM(..), x)
#                    |  cob_move_fig(COB_FIG_..., x)   (um por destino)
#   INITIALIZE    ->  expandir o grupo em itens elementares (sem FILLER):
#                    alfanumérico -> espaços, numérico -> zeros, ou o valor
#                    de REPLACING.
#
# Use as funções de codegen/expressions.py e emita com ctx.emit(...).

from parser import ast  # noqa: F401
from semantics import DataItemInfo
from .context import Context
from .expressions import (field_ptr, figurative_constant, num_expr)
from .registry import handles  # noqa: F401


def _sum_values(ctx: Context, values: list[ast.Expr]) -> str:
  if not values:
    raise ctx.error("operação aritmética sem operandos")
  result = num_expr(ctx, values[0])
  for value in values[1:]:
    result = f"cob_add({result}, {num_expr(ctx, value)})"
  return result


@handles(ast.Display)
def emit_display(ctx: Context, node: ast.Display) -> None:
  for item in node.items:
    if isinstance(item, ast.Literal) and item.kind == "numeric":
      ctx.emit(f"cob_display_field(&{ctx.literal(item.value)});")
    elif isinstance(item, ast.Figurative):
      values = {"ZERO": "0", "SPACE": " ", "QUOTE": '"'}
      value = values.get(item.name)
      if value is None:
        raise ctx.error(f"DISPLAY de {item.name} não suportado", item)
      ctx.emit(f"cob_display_field(&{ctx.literal(value)});")
    else:
      ctx.emit(f"cob_display_field({field_ptr(ctx, item)});")
  if not node.no_advancing:
    ctx.emit("cob_display_newline();")


@handles(ast.Accept)
def emit_accept(ctx: Context, node: ast.Accept) -> None:
  ctx.emit(f"cob_accept({field_ptr(ctx, node.target)});")


@handles(ast.Move)
def emit_move(ctx: Context, node: ast.Move) -> None:
  for target in node.targets:
    dst = field_ptr(ctx, target)
    if isinstance(node.source, ast.Figurative):
      ctx.emit(f"cob_move_fig({figurative_constant(node.source)}, {dst});")
    elif isinstance(node.source, ast.Literal) and node.source.kind == "numeric":
      ctx.emit(f"cob_move_num({num_expr(ctx, node.source)}, {dst});")
    else:
      ctx.emit(f"cob_move({field_ptr(ctx, node.source)}, {dst});")


@handles(ast.Compute)
def emit_compute(ctx: Context, node: ast.Compute) -> None:
  value = num_expr(ctx, node.expr)
  for target in node.targets:
    ctx.emit(f"(void)cob_store({value}, {field_ptr(ctx, target)});")


@handles(ast.Add)
def emit_add(ctx: Context, node: ast.Add) -> None:
  values = _sum_values(ctx, node.values)
  if node.giving:
    for target in node.giving:
      ctx.emit(f"(void)cob_store({values}, {field_ptr(ctx, target)});")
  else:
    for target in node.targets:
      dst = field_ptr(ctx, target)
      ctx.emit(f"(void)cob_store(cob_add(cob_num_from_field({dst}), "
               f"{values}), {dst});")


@handles(ast.Subtract)
def emit_subtract(ctx: Context, node: ast.Subtract) -> None:
  values = _sum_values(ctx, node.values)
  if node.giving:
    for source in node.targets:
      base = num_expr(ctx, source)
      for target in node.giving:
        ctx.emit(f"(void)cob_store(cob_sub({base}, {values}), "
                 f"{field_ptr(ctx, target)});")
  else:
    for target in node.targets:
      dst = field_ptr(ctx, target)
      ctx.emit(f"(void)cob_store(cob_sub(cob_num_from_field({dst}), "
               f"{values}), {dst});")


def _descendants(item: DataItemInfo) -> list[DataItemInfo]:
  if item.children:
    result = []
    for child in item.children:
      result.extend(_descendants(child))
    return result
  return [item]


def _replacement(ctx: Context, item: DataItemInfo,
                 replacing: list[ast.Replacing]) -> ast.Expr | None:
  category = "NUMERIC" if item.category in ("numeric", "numeric_edited") else \
             "ALPHANUMERIC" if item.category in ("alphanumeric", "group") else None
  for replacement in replacing:
    if replacement.category == category:
      return replacement.value
  return None


@handles(ast.Initialize)
def emit_initialize(ctx: Context, node: ast.Initialize) -> None:
  for target in node.targets:
    item = ctx.resolve(target)
    descendants = _descendants(item)
    counts = []
    node_item = item
    while node_item is not None:
      if node_item.occurs:
        counts.append(node_item.occurs)
      node_item = node_item.parent
    counts = list(reversed(counts))

    for descendant in descendants:
      if descendant.name is None:
        continue
      dst_ref = ast.Ref(descendant.name, list(target.subscripts),
                        line=target.line)
      dst = field_ptr(ctx, dst_ref)
      replacement = _replacement(ctx, descendant, node.replacing)
      if replacement is not None:
        if isinstance(replacement, ast.Figurative):
          ctx.emit(f"cob_move_fig({figurative_constant(replacement)}, {dst});")
        elif isinstance(replacement, ast.Literal) and replacement.kind == "numeric":
          ctx.emit(f"cob_move_num({num_expr(ctx, replacement)}, {dst});")
        else:
          ctx.emit(f"cob_move({field_ptr(ctx, replacement)}, {dst});")
      elif descendant.category in ("numeric", "numeric_edited"):
        ctx.emit(f"cob_move_fig(COB_FIG_ZERO, {dst});")
      else:
        ctx.emit(f"cob_move_fig(COB_FIG_SPACE, {dst});")
