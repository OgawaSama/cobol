# Handlers mínimos de DISPLAY/ACCEPT/MOVE/COMPUTE, só para os testes da
# Parte 2 rodarem programas completos antes da Parte 1 entregar os reais.
# Só registra o que ainda não tem handler (setdefault).

from codegen.expressions import (field_ptr, figurative_constant,
                                 num_expr)
from codegen.registry import HANDLERS
from parser import ast


def stub_display(ctx, node):
  for item in node.items:
    if isinstance(item, ast.Literal) and item.kind == "numeric":
      raise ctx.error("stub: DISPLAY de literal numérico", node)
    ctx.emit(f"cob_display_field({field_ptr(ctx, item)});")
  if not node.no_advancing:
    ctx.emit("cob_display_newline();")


def stub_accept(ctx, node):
  ctx.emit(f"cob_accept({field_ptr(ctx, node.target)});")


def stub_move(ctx, node):
  for target in node.targets:
    dst = field_ptr(ctx, target)
    source = node.source
    if isinstance(source, ast.Figurative):
      ctx.emit(f"cob_move_fig({figurative_constant(source)}, {dst});")
    elif isinstance(source, ast.Literal) and source.kind == "numeric":
      ctx.emit(f"cob_move_num({num_expr(ctx, source)}, {dst});")
    else:
      ctx.emit(f"cob_move({field_ptr(ctx, source)}, {dst});")


def stub_compute(ctx, node):
  for target in node.targets:
    ctx.emit(f"(void)cob_store({num_expr(ctx, node.expr)}, "
             f"{field_ptr(ctx, target)});")


_installed = []


def install():
  for node_type, handler in ((ast.Display, stub_display),
                             (ast.Accept, stub_accept),
                             (ast.Move, stub_move),
                             (ast.Compute, stub_compute)):
    if node_type not in HANDLERS:
      HANDLERS[node_type] = handler
      _installed.append(node_type)


def uninstall():
  while _installed:
    del HANDLERS[_installed.pop()]
