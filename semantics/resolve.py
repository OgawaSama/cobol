# Resolução de nomes de dados.

from parser import ast

from .symbols import AnnotatedProgram, DataItemInfo, SemanticError


def resolve(annotated: AnnotatedProgram, name: str,
            line: int = 0) -> DataItemInfo:
  # Os nomes podem se repetir (ver AnnotatedProgram.items); só é erro se a
  # referência for ambígua. [TODO] qualificação com OF/IN para desambiguar.
  candidates = annotated.lookup(name)
  if not candidates:
    raise SemanticError(f"'{name}' não está declarado", line)
  if len(candidates) > 1:
    raise SemanticError(f"referência ambígua a '{name}'", line)
  return candidates[0]


def resolve_ref(annotated: AnnotatedProgram, ref: ast.Ref) -> DataItemInfo:
  return resolve(annotated, ref.name, ref.line)
