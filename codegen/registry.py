# Registro de handlers de comandos. Cada parte registra os seus no próprio
# módulo, assim ninguém edita o arquivo do outro:
#
#   @handles(ast.Move)
#   def emit_move(ctx: Context, node: ast.Move) -> None:
#     ctx.emit("cob_move(...);")
#
# Quem precisar emitir comandos aninhados (IF, PERFORM em linha...) chama
# emit_statements(ctx, lista).

from typing import Callable

from parser import ast

from .context import CodegenError, Context

Handler = Callable[[Context, ast.Node], None]
HANDLERS: dict[type, Handler] = {}


def handles(*node_types: type):
  def register(function: Handler) -> Handler:
    for node_type in node_types:
      if node_type in HANDLERS:
        raise RuntimeError(f"handler duplicado para {node_type.__name__}")
      HANDLERS[node_type] = function
    return function
  return register


def emit_statement(ctx: Context, node: ast.Node) -> None:
  handler = HANDLERS.get(type(node))
  if handler is None:
    raise CodegenError(f"comando {type(node).__name__} ainda não "
                       f"implementado no gerador", node.line)
  handler(ctx, node)


def emit_statements(ctx: Context, statements: list[ast.Node]) -> None:
  for statement in statements:
    emit_statement(ctx, statement)
