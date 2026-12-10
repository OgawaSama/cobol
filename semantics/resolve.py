# Resolução de nomes de dados.

from parser import ast

from .symbols import AnnotatedProgram, DataItemInfo, SemanticError


def _has_ancestors(item: DataItemInfo, qualifiers: list[str]) -> bool:
  # Os qualificadores, do mais interno ao mais externo, aparecem nessa
  # ordem na cadeia de grupos do item (podendo haver grupos no meio).
  ancestor = item.parent
  for qualifier in qualifiers:
    while ancestor is not None and ancestor.name != qualifier:
      ancestor = ancestor.parent
    if ancestor is None:
      return False
    ancestor = ancestor.parent
  return True


def resolve(annotated: AnnotatedProgram, name: str, line: int = 0,
            qualifiers: list[str] | None = None) -> DataItemInfo:
  # Os nomes podem se repetir (ver AnnotatedProgram.items); só é erro se a
  # referência for ambígua. NOME OF GRUPO desambigua.
  candidates = annotated.lookup(name)
  if not candidates:
    raise SemanticError(f"'{name}' não está declarado", line)
  if qualifiers:
    candidates = [c for c in candidates
                  if _has_ancestors(c, [q.upper() for q in qualifiers])]
    if not candidates:
      raise SemanticError(
        f"'{name}' não pertence a {' OF '.join(qualifiers)}", line)
  if len(candidates) > 1:
    raise SemanticError(f"referência ambígua a '{name}'", line)
  return candidates[0]


def resolve_ref(annotated: AnnotatedProgram, ref: ast.Ref) -> DataItemInfo:
  return resolve(annotated, ref.name, ref.line, ref.qualifiers)
