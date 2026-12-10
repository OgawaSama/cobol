# Tabela de símbolos e layout de memória.
#
# CONTRATO entre a semântica (Parte 1) e o gerador de C (Parte 2):
# analyze() devolve um AnnotatedProgram, e o gerador só olha para ele e
# para a AST. Mudanças aqui precisam ser aprovadas pelos três.
#
# Modelo de memória: cada "área" é um buffer de bytes no C gerado.
#   "working"      WORKING-STORAGE (itens 01 e 77, em sequência)
#   "linkage"      LINKAGE SECTION (ponteiros recebidos no CALL)
#   "file:<NOME>"  buffer de registro de um FD (todo 01 do FD começa em 0)
#   "special"      registros especiais (RETURN-CODE); vivem no runtime
# Um item é (área, offset, size). Itens de grupo se sobrepõem aos filhos.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from parser import ast

# Valores de DataItemInfo.category
ALPHANUMERIC = "alphanumeric"
NUMERIC = "numeric"
NUMERIC_EDITED = "numeric_edited"
GROUP = "group"


class SemanticError(Exception):
  # Erro semântico, sempre com a linha do fonte
  def __init__(self, message: str, line: int = 0):
    self.line = line
    if line:
      message = f"Linha {line}: {message}"
    super().__init__(message)


@dataclass(eq=False)
class DataItemInfo:
  name: Optional[str]            # None = FILLER
  level: int
  area: str                      # ver o topo do arquivo
  offset: int                    # byte inicial dentro da área
  size: int                      # bytes de UMA ocorrência
  category: str                  # ALPHANUMERIC, NUMERIC, ...
  digits: int = 0                # numérico: total de dígitos (sem o V)
  scale: int = 0                 # numérico: dígitos depois da vírgula
  signed: bool = False
  usage: str = "DISPLAY"         # COMP é guardado como DISPLAY
  edit_mask: Optional[str] = None  # numeric_edited: máscara expandida
  occurs: Optional[int] = None   # nº de ocorrências deste item
  occurs_strides: list[int] = field(default_factory=list)
  # bytes entre ocorrências, do OCCURS mais externo para o mais interno,
  # incluindo o do próprio item. Vazio = não está dentro de OCCURS.
  parent: Optional[DataItemInfo] = None
  children: list[DataItemInfo] = field(default_factory=list)
  initial_value: Optional[ast.Expr] = None   # VALUE, se houver
  c_name: str = ""               # identificador C único do cob_field
  external: bool = False         # True = declarado no runtime (RETURN-CODE)
  redefines: Optional[DataItemInfo] = None  # item cuja área este reaproveita
  line: int = 0

  @property
  def total_size(self) -> int:
    # Bytes ocupados por todas as ocorrências
    return self.size * (self.occurs or 1)

  @property
  def is_group(self) -> bool:
    return self.category == GROUP

  def __repr__(self) -> str:
    return (f"DataItemInfo({self.name!r}, level={self.level}, "
            f"area={self.area!r}, offset={self.offset}, size={self.size}, "
            f"category={self.category})")


@dataclass(eq=False)
class ConditionInfo:
  # Nome de condição (nível 88): vale quando "item" tem um dos valores
  name: str
  item: DataItemInfo             # o item de dados ao qual a condição pertence
  values: list                   # pares (inicio, fim ou None) de ast.Expr
  line: int = 0


@dataclass(eq=False)
class FileInfo:
  name: str
  c_name: str                    # identificador C do cob_file
  path: str                      # nome externo (ASSIGN TO)
  organization: str              # "LINE SEQUENTIAL", "SEQUENTIAL"...
  area: str                      # "file:<NOME>"
  records: list[DataItemInfo] = field(default_factory=list)  # os 01 do FD
  file_status: Optional[ast.Ref] = None

  @property
  def record(self) -> DataItemInfo:
    # Registro principal: o primeiro 01 do FD
    return self.records[0]


@dataclass(eq=False)
class AnnotatedProgram:
  ast: ast.Program
  decimal_comma: bool
  # nome -> itens com esse nome. Vários itens podem ter o mesmo nome
  # (ex.: TAB-ENT-LINHA é o 01 e o 05 filho em CAD0005A). Só é erro
  # quando uma referência fica ambígua.
  items: dict[str, list[DataItemInfo]] = field(default_factory=dict)
  all_items: list[DataItemInfo] = field(default_factory=list)  # em ordem
  roots: list[DataItemInfo] = field(default_factory=list)      # 01 e 77
  files: dict[str, FileInfo] = field(default_factory=dict)
  conditions: dict[str, ConditionInfo] = field(default_factory=dict)
  area_sizes: dict[str, int] = field(default_factory=dict)
  using: list[str] = field(default_factory=list)  # nomes na LINKAGE
  # Procedimento
  sections: dict[str, ast.Section] = field(default_factory=dict)
  paragraphs: dict[str, tuple[Optional[str], ast.Paragraph]] = field(
    default_factory=dict)   # nome -> (section dona ou None, parágrafo)

  def lookup(self, name: str) -> list[DataItemInfo]:
    return self.items.get(name.upper(), [])
