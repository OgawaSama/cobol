# Árvore sintática abstrata (AST) do COBOL.
#
# Convenções:
# - todo nó tem `line` (linha do fonte onde começa), passado por nome;
# - nomes de dados, arquivos e procedimentos são strings em maiúsculas;
# - listas de comandos são planas: o ponto final só delimita escopo e
#   não aparece na AST.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Union


@dataclass
class Node:
  # A linha não entra na comparação: dois nós iguais em linhas
  # diferentes são considerados iguais (útil nos testes).
  line: int = field(default=0, kw_only=True, compare=False)


# ---------------------------------------------------------------------
# Expressões e operandos
# ---------------------------------------------------------------------

@dataclass
class Ref(Node):
  # Referência a dado: NOME, NOME(i), NOME(i)(ini:tam), NOME(ini:tam)
  name: str
  subscripts: list[Expr] = field(default_factory=list)
  refmod: Optional[RefMod] = None


@dataclass
class RefMod(Node):
  # Referência modificada (ini:tam); length None = até o fim do campo
  start: Expr
  length: Optional[Expr] = None


@dataclass
class Literal(Node):
  # kind: "numeric" ou "alphanumeric".
  # Numérico guarda o texto do número, com sinal se houver ("-1", "3.5").
  # Alfanumérico guarda o conteúdo sem aspas.
  value: str
  kind: str


@dataclass
class Figurative(Node):
  # Constante figurativa, nome canônico no singular:
  # ZERO, SPACE, HIGH-VALUE, LOW-VALUE, QUOTE
  name: str
  all: bool = False


@dataclass
class BinOp(Node):
  # op: "+", "-", "*", "/", "**"
  op: str
  left: Expr
  right: Expr


@dataclass
class UnaryOp(Node):
  # op: "+" ou "-"
  op: str
  operand: Expr


@dataclass
class FunctionCall(Node):
  # FUNCTION NOME(args) [(ini:tam)]
  name: str
  args: list[Expr] = field(default_factory=list)
  refmod: Optional[RefMod] = None


@dataclass
class LengthOf(Node):
  target: Ref


Expr = Union[Ref, Literal, Figurative, BinOp, UnaryOp, FunctionCall,
             LengthOf]


# ---------------------------------------------------------------------
# Condições
# ---------------------------------------------------------------------

@dataclass
class Relation(Node):
  # op normalizado: "=", "<>", "<", ">", "<=", ">=".
  # "A NOT EQUAL B" vira op "<>", "A NOT LESS B" vira ">=", etc.
  left: Expr
  op: str
  right: Expr


@dataclass
class ClassCondition(Node):
  # A IS [NOT] NUMERIC | ALPHABETIC
  subject: Expr
  class_name: str
  negated: bool = False


@dataclass
class And(Node):
  left: Condition
  right: Condition


@dataclass
class Or(Node):
  left: Condition
  right: Condition


@dataclass
class Not(Node):
  operand: Condition


Condition = Union[Relation, ClassCondition, And, Or, Not]


# Objetos de WHEN do EVALUATE que dependem do sujeito:
@dataclass
class PartialRelation(Node):
  # WHEN LESS 18  ->  sujeito < 18
  op: str
  value: Expr


@dataclass
class PartialClass(Node):
  # WHEN IS NOT NUMERIC  ->  sujeito IS NOT NUMERIC
  class_name: str
  negated: bool = False


# ---------------------------------------------------------------------
# Comandos (PROCEDURE DIVISION)
# ---------------------------------------------------------------------

@dataclass
class Display(Node):
  items: list[Expr]
  no_advancing: bool = False


@dataclass
class Accept(Node):
  # source: None (teclado) ou "DATE", "TIME", "DAY", "DAY-OF-WEEK"...
  target: Ref
  source: Optional[str] = None


@dataclass
class Move(Node):
  source: Expr
  targets: list[Ref]


@dataclass
class Add(Node):
  # ADD values TO targets            -> giving vazio
  # ADD values [TO x] GIVING giving  -> resultado em giving
  values: list[Expr]
  targets: list[Ref] = field(default_factory=list)
  giving: list[Ref] = field(default_factory=list)


@dataclass
class Subtract(Node):
  # SUBTRACT values FROM targets [GIVING giving]
  values: list[Expr]
  targets: list[Ref] = field(default_factory=list)
  giving: list[Ref] = field(default_factory=list)


@dataclass
class Compute(Node):
  targets: list[Ref]
  expr: Expr
  rounded: bool = False


@dataclass
class If(Node):
  condition: Condition
  then_branch: list[Statement]
  else_branch: list[Statement] = field(default_factory=list)


@dataclass
class When(Node):
  # objects: valores comparados com o sujeito (Expr), PartialRelation,
  # PartialClass ou, com EVALUATE TRUE, condições completas.
  # Vários WHEN seguidos sem comandos entre eles viram um só When.
  objects: list[Union[Expr, PartialRelation, PartialClass, Condition]]
  body: list[Statement]


@dataclass
class Evaluate(Node):
  # subject: Expr, ou None para EVALUATE TRUE
  subject: Optional[Expr]
  whens: list[When]
  other: Optional[list[Statement]] = None


@dataclass
class Varying(Node):
  # VARYING var FROM start BY step
  var: Ref
  start: Expr
  step: Expr


@dataclass
class Perform(Node):
  # Fora de linha: target (e through) preenchidos, body None.
  # Em linha: target None, body com os comandos até END-PERFORM.
  # Repetição (no máximo uma): times, until, ou varying + until.
  target: Optional[str] = None
  through: Optional[str] = None
  body: Optional[list[Statement]] = None
  times: Optional[Expr] = None
  until: Optional[Condition] = None
  varying: Optional[Varying] = None
  test_after: bool = False


@dataclass
class GoTo(Node):
  target: str


@dataclass
class OpenFile(Node):
  # mode: "INPUT", "OUTPUT", "EXTEND", "I-O"
  mode: str
  name: str


@dataclass
class Open(Node):
  files: list[OpenFile]


@dataclass
class Close(Node):
  files: list[str]


@dataclass
class Read(Node):
  # at_end / not_at_end: None quando a cláusula não aparece
  file: str
  into: Optional[Ref] = None
  at_end: Optional[list[Statement]] = None
  not_at_end: Optional[list[Statement]] = None


@dataclass
class Write(Node):
  record: str
  source: Optional[Ref] = None


@dataclass
class Replacing(Node):
  # INITIALIZE ... REPLACING category BY value
  # category: "ALPHANUMERIC", "NUMERIC", "ALPHABETIC"
  category: str
  value: Expr


@dataclass
class Initialize(Node):
  targets: list[Ref]
  replacing: list[Replacing] = field(default_factory=list)


@dataclass
class Tallying(Node):
  # counter FOR mode pattern; mode: "ALL", "LEADING" ou "CHARACTERS"
  # (pattern None)
  counter: Ref
  mode: str
  pattern: Optional[Expr] = None


@dataclass
class Inspect(Node):
  # Por enquanto só INSPECT ... TALLYING
  target: Expr
  tallying: list[Tallying]


@dataclass
class Call(Node):
  program: Expr
  using: list[Ref] = field(default_factory=list)


@dataclass
class StopRun(Node):
  pass


@dataclass
class Goback(Node):
  pass


@dataclass
class Continue(Node):
  pass


@dataclass
class Exit(Node):
  # EXIT (parágrafo vazio) ou EXIT PROGRAM
  program: bool = False


Statement = Union[Display, Accept, Move, Add, Subtract, Compute, If,
                  Evaluate, Perform, GoTo, Open, Close, Read, Write,
                  Initialize, Inspect, Call, StopRun, Goback, Continue,
                  Exit]


# ---------------------------------------------------------------------
# Estrutura do programa
# ---------------------------------------------------------------------

@dataclass
class Paragraph(Node):
  # name None = comandos antes do primeiro parágrafo da section/divisão
  name: Optional[str]
  statements: list[Statement] = field(default_factory=list)


@dataclass
class Section(Node):
  name: str
  paragraphs: list[Paragraph] = field(default_factory=list)


@dataclass
class DataItem(Node):
  # level: 1-49 ou 77. name None = FILLER.
  # picture: texto da PIC como escrito ("9(05)V99"), None em grupos.
  # usage: "DISPLAY" (padrão) ou "COMP".
  # value: valor inicial (Literal ou Figurative) ou None.
  # occurs: número de ocorrências ou None.
  level: int
  name: Optional[str]
  picture: Optional[str] = None
  usage: str = "DISPLAY"
  value: Optional[Expr] = None
  occurs: Optional[int] = None
  children: list[DataItem] = field(default_factory=list)


@dataclass
class Select(Node):
  # SELECT name ASSIGN TO path ORGANIZATION IS organization
  name: str
  path: str
  organization: str = "SEQUENTIAL"
  file_status: Optional[Ref] = None


@dataclass
class FileDescription(Node):
  name: str
  records: list[DataItem] = field(default_factory=list)


@dataclass
class Program(Node):
  # Procedimento: se o programa usa SECTIONs, `sections` é preenchido e
  # `paragraphs` fica vazio; senão, o contrário.
  program_id: str
  decimal_comma: bool = False
  selects: list[Select] = field(default_factory=list)
  file_descriptions: list[FileDescription] = field(default_factory=list)
  working_storage: list[DataItem] = field(default_factory=list)
  linkage: list[DataItem] = field(default_factory=list)
  using: list[Ref] = field(default_factory=list)
  sections: list[Section] = field(default_factory=list)
  paragraphs: list[Paragraph] = field(default_factory=list)
