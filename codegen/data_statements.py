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
from .expressions import (FIGURATIVE_CONSTANTS, field_ptr,
                          figurative_constant, is_numeric_expr, num_expr)
from .registry import emit_statements, handles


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


ACCEPT_KINDS = {
  ("DATE", None): "COB_ACCEPT_DATE",
  ("DATE", "YYYYMMDD"): "COB_ACCEPT_DATE_YYYYMMDD",
  ("DAY", None): "COB_ACCEPT_DAY",
  ("DAY", "YYYYDDD"): "COB_ACCEPT_DAY_YYYYDDD",
  ("DAY-OF-WEEK", None): "COB_ACCEPT_DAY_OF_WEEK",
  ("TIME", None): "COB_ACCEPT_TIME",
}


@handles(ast.Accept)
def emit_accept(ctx: Context, node: ast.Accept) -> None:
  target = field_ptr(ctx, node.target)
  if node.source is None:
    ctx.emit(f"cob_accept({target});")
    return
  kind = ACCEPT_KINDS.get((node.source, node.format))
  if kind is None:
    raise ctx.error(f"ACCEPT FROM {node.source} não suportado", node)
  ctx.emit(f"cob_accept_special({kind}, {target});")


def move_value(ctx: Context, source: ast.Expr, dst: str) -> None:
  # MOVE de um operando para um destino (expressão C "cob_field *")
  if isinstance(source, ast.Figurative):
    if source.all and source.name not in FIGURATIVE_CONSTANTS:
      ctx.emit(f"cob_move_all(&{ctx.literal(source.name)}, {dst});")
    else:
      ctx.emit(f"cob_move_fig({figurative_constant(source)}, {dst});")
  elif is_numeric_expr(source):
    ctx.emit(f"cob_move_num({num_expr(ctx, source)}, {dst});")
  else:
    ctx.emit(f"cob_move({field_ptr(ctx, source)}, {dst});")


def _elementary_by_name(item: DataItemInfo) -> dict[str, DataItemInfo]:
  # Itens elementares nomeados abaixo do grupo (primeiro de cada nome);
  # os dentro de OCCURS ficam de fora (precisariam de subscrito).
  found: dict[str, DataItemInfo] = {}
  for child in item.children:
    if child.children:
      for name, nested in _elementary_by_name(child).items():
        found.setdefault(name, nested)
    elif child.name and not child.occurs_strides and not child.redefines:
      found.setdefault(child.name, child)
  return found


def _emit_move_corresponding(ctx: Context, node: ast.Move) -> None:
  if not isinstance(node.source, ast.Ref):
    raise ctx.error("MOVE CORRESPONDING precisa de grupos", node)
  source = ctx.resolve(node.source)
  sources = _elementary_by_name(source)
  for target_ref in node.targets:
    target = ctx.resolve(target_ref)
    for name, destination in _elementary_by_name(target).items():
      if name in sources:
        ctx.emit(f"cob_move(&{sources[name].c_name}, "
                 f"&{destination.c_name});")


@handles(ast.Move)
def emit_move(ctx: Context, node: ast.Move) -> None:
  if node.corresponding:
    _emit_move_corresponding(ctx, node)
    return
  for target in node.targets:
    move_value(ctx, node.source, field_ptr(ctx, target))


def _emit_stores(ctx: Context, node, stores: list[tuple[str, str]]) -> None:
  # stores: (valor cob_num, destino cob_field *). Trata ROUNDED e
  # ON SIZE ERROR / NOT ON SIZE ERROR.
  checked = (node.on_size_error is not None
             or node.not_on_size_error is not None)
  flags = []
  if node.rounded:
    flags.append("COB_STORE_ROUNDED")
  if checked:
    flags.append("COB_STORE_SIZE_ERROR")
  if not flags:
    for value, dst in stores:
      ctx.emit(f"(void)cob_store({value}, {dst});")
    return
  options = " | ".join(flags)
  if not checked:
    for value, dst in stores:
      ctx.emit(f"(void)cob_store_opt({value}, {dst}, {options});")
    return
  error = ctx.temp("size_error")
  with ctx.block("{"):
    ctx.emit(f"int {error} = 0;")
    for value, dst in stores:
      ctx.emit(f"{error} |= cob_store_opt({value}, {dst}, {options});")
    ctx.emit(f"if ({error}) {{")
    ctx.level += 1
    emit_statements(ctx, node.on_size_error or [])
    ctx.level -= 1
    if node.not_on_size_error is not None:
      ctx.emit("} else {")
      ctx.level += 1
      emit_statements(ctx, node.not_on_size_error)
      ctx.level -= 1
    ctx.emit("}")


@handles(ast.Compute)
def emit_compute(ctx: Context, node: ast.Compute) -> None:
  value = num_expr(ctx, node.expr)
  _emit_stores(ctx, node, [(value, field_ptr(ctx, target))
                           for target in node.targets])


@handles(ast.Add)
def emit_add(ctx: Context, node: ast.Add) -> None:
  values = _sum_values(ctx, node.values)
  if node.giving:
    stores = [(values, field_ptr(ctx, target)) for target in node.giving]
  else:
    stores = []
    for target in node.targets:
      dst = field_ptr(ctx, target)
      stores.append((f"cob_add(cob_num_from_field({dst}), {values})", dst))
  _emit_stores(ctx, node, stores)


@handles(ast.Subtract)
def emit_subtract(ctx: Context, node: ast.Subtract) -> None:
  values = _sum_values(ctx, node.values)
  stores = []
  if node.giving:
    for source in node.targets:
      base = num_expr(ctx, source)
      for target in node.giving:
        stores.append((f"cob_sub({base}, {values})",
                       field_ptr(ctx, target)))
  else:
    for target in node.targets:
      dst = field_ptr(ctx, target)
      stores.append((f"cob_sub(cob_num_from_field({dst}), {values})", dst))
  _emit_stores(ctx, node, stores)


@handles(ast.Multiply)
def emit_multiply(ctx: Context, node: ast.Multiply) -> None:
  factor = num_expr(ctx, node.factor)
  stores = []
  if node.giving:
    product = f"cob_mul({factor}, {num_expr(ctx, node.targets[0])})"
    stores = [(product, field_ptr(ctx, target)) for target in node.giving]
  else:
    for target in node.targets:
      dst = field_ptr(ctx, target)
      stores.append((f"cob_mul({factor}, cob_num_from_field({dst}))", dst))
  _emit_stores(ctx, node, stores)


@handles(ast.Divide)
def emit_divide(ctx: Context, node: ast.Divide) -> None:
  divisor = num_expr(ctx, node.divisor)
  stores = []
  if node.giving:
    dividend = num_expr(ctx, node.dividend)
    quotient = f"cob_div({dividend}, {divisor})"
    destinations = [field_ptr(ctx, target) for target in node.giving]
    stores = [(quotient, dst) for dst in destinations]
    if node.remainder is not None:
      # resto = dividendo - quociente guardado * divisor
      stored = f"cob_num_from_field({destinations[0]})"
      remainder = f"cob_sub({dividend}, cob_mul({stored}, {divisor}))"
      stores.append((remainder, field_ptr(ctx, node.remainder)))
  else:
    for target in node.targets:
      dst = field_ptr(ctx, target)
      stores.append((f"cob_div(cob_num_from_field({dst}), {divisor})", dst))
  _emit_stores(ctx, node, stores)


@handles(ast.Set)
def emit_set(ctx: Context, node: ast.Set) -> None:
  for target in node.targets:
    condition = ctx.annotated.conditions.get(target.name.upper())
    if condition is not None:
      # SET nome-de-condição TO TRUE: move o primeiro valor do 88
      if node.flag is not True:
        raise ctx.error("só SET condição TO TRUE é suportado", node)
      if condition.item.occurs_strides:
        raise ctx.error("nome de condição dentro de OCCURS não suportado",
                        node)
      move_value(ctx, condition.values[0][0], "&" + condition.item.c_name)
      continue
    if node.value is None:
      raise ctx.error(f"SET {target.name}: esperado um valor", node)
    dst = field_ptr(ctx, target)
    value = num_expr(ctx, node.value)
    if node.mode == "TO":
      ctx.emit(f"(void)cob_store({value}, {dst});")
    else:
      op = "cob_add" if node.mode == "UP" else "cob_sub"
      ctx.emit(f"(void)cob_store({op}(cob_num_from_field({dst}), {value}), "
               f"{dst});")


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
