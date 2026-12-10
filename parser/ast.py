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
  # qualifiers: NOME OF GRUPO OF ... -> ["GRUPO", ...] (do mais interno)
  name: str
  subscripts: list[Expr] = field(default_factory=list)
  refmod: Optional[RefMod] = None
  qualifiers: list[str] = field(default_factory=list)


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


@dataclass
class NameCondition(Node):
  # IF PEDIDO-APROVADO: nome de condição (nível 88) usado sozinho
  ref: Ref


Condition = Union[Relation, ClassCondition, NameCondition, And, Or, Not]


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
  format: Optional[str] = None   # DATE YYYYMMDD, DAY YYYYDDD


@dataclass
class Move(Node):
  # corresponding: MOVE CORRESPONDING grupo TO grupo
  source: Expr
  targets: list[Ref]
  corresponding: bool = False


@dataclass
class Add(Node):
  # ADD values TO targets            -> giving vazio
  # ADD values [TO x] GIVING giving  -> resultado em giving
  values: list[Expr]
  targets: list[Ref] = field(default_factory=list)
  giving: list[Ref] = field(default_factory=list)
  rounded: bool = False
  on_size_error: Optional[list[Statement]] = None
  not_on_size_error: Optional[list[Statement]] = None


@dataclass
class Subtract(Node):
  # SUBTRACT values FROM targets [GIVING giving]
  values: list[Expr]
  targets: list[Ref] = field(default_factory=list)
  giving: list[Ref] = field(default_factory=list)
  rounded: bool = False
  on_size_error: Optional[list[Statement]] = None
  not_on_size_error: Optional[list[Statement]] = None


@dataclass
class Compute(Node):
  targets: list[Ref]
  expr: Expr
  rounded: bool = False
  on_size_error: Optional[list[Statement]] = None
  not_on_size_error: Optional[list[Statement]] = None


@dataclass
class Multiply(Node):
  # MULTIPLY factor BY targets            -> giving vazio (alvo = resultado)
  # MULTIPLY factor BY value GIVING giving -> targets = [value]
  factor: Expr
  targets: list[Expr]
  giving: list[Ref] = field(default_factory=list)
  rounded: bool = False
  on_size_error: Optional[list[Statement]] = None
  not_on_size_error: Optional[list[Statement]] = None


@dataclass
class Divide(Node):
  # DIVIDE divisor INTO targets                 -> dividend None, giving vazio
  # DIVIDE divisor INTO dividend GIVING giving  -> dividend preenchido
  # DIVIDE dividend BY divisor GIVING giving    -> dividend preenchido
  # remainder: REMAINDER r (só com GIVING)
  divisor: Expr
  dividend: Optional[Expr] = None
  targets: list[Ref] = field(default_factory=list)
  giving: list[Ref] = field(default_factory=list)
  remainder: Optional[Ref] = None
  rounded: bool = False
  on_size_error: Optional[list[Statement]] = None
  not_on_size_error: Optional[list[Statement]] = None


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
class ReplacingClause(Node):
  # REPLACING mode pattern BY replacement; mode: ALL, LEADING, FIRST
  # ou CHARACTERS (pattern None)
  mode: str
  pattern: Optional[Expr]
  replacement: Expr


@dataclass
class Inspect(Node):
  # INSPECT target [TALLYING ...] [REPLACING ...]
  target: Expr
  tallying: list[Tallying] = field(default_factory=list)
  replacing: list[ReplacingClause] = field(default_factory=list)


@dataclass
class Delimiter(Node):
  # DELIMITED BY [ALL] value
  value: Expr
  all: bool = False


@dataclass
class UnstringInto(Node):
  target: Ref
  count: Optional[Ref] = None      # COUNT IN
  delimiter: Optional[Ref] = None  # DELIMITER IN


@dataclass
class Unstring(Node):
  source: Expr
  delimiters: list[Delimiter]       # alternativas (OR)
  into: list[UnstringInto]
  tallying: Optional[Ref] = None
  pointer: Optional[Ref] = None
  on_overflow: Optional[list[Statement]] = None
  not_on_overflow: Optional[list[Statement]] = None


@dataclass
class StringPart(Node):
  # Um ou mais valores com o mesmo DELIMITED BY (None = SIZE)
  values: list[Expr]
  delimiter: Optional[Expr] = None


@dataclass
class StringStmt(Node):
  parts: list[StringPart]
  target: Ref
  pointer: Optional[Ref] = None
  on_overflow: Optional[list[Statement]] = None
  not_on_overflow: Optional[list[Statement]] = None


@dataclass
class Set(Node):
  # SET a b TO TRUE|FALSE  -> flag True/False
  # SET a TO valor         -> mode "TO", value
  # SET a UP|DOWN BY valor -> mode "UP"/"DOWN", value
  targets: list[Ref]
  mode: str = "TO"
  value: Optional[Expr] = None
  flag: Optional[bool] = None


@dataclass
class Call(Node):
  program: Expr
  using: list[Expr] = field(default_factory=list)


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
  # EXIT (parágrafo vazio), EXIT PROGRAM, EXIT PERFORM [CYCLE],
  # EXIT PARAGRAPH ou EXIT SECTION
  program: bool = False
  perform: bool = False
  cycle: bool = False
  paragraph: bool = False
  section: bool = False


Statement = Union[Display, Accept, Move, Add, Subtract, Compute, If,
                  Evaluate, Perform, GoTo, Open, Close, Read, Write,
                  Initialize, Inspect, Call, StopRun, Goback, Continue,
                  Exit, Multiply, Divide, Set, Unstring, StringStmt]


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
class ConditionName(Node):
  # 88 nome VALUE a [THRU b], c ...  -> pares (inicio, fim ou None)
  name: str
  values: list[tuple[Expr, Optional[Expr]]]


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
  redefines: Optional[str] = None
  children: list[DataItem] = field(default_factory=list)
  conditions: list[ConditionName] = field(default_factory=list)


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
