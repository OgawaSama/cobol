# Analisador sintático de COBOL: descida recursiva sobre a lista de
# tokens do lexer, produzindo a AST de parser/ast.py.
#
# Regra de escopo importante: uma lista de comandos termina no primeiro
# token que não começa um comando (".", ELSE, WHEN, END-xxx, AT END...).
# Por isso um IF sem END-IF é fechado naturalmente por um END-PERFORM ou
# pelo ponto final, como no COBOL.

from lexer.tokens import Token, TokenType

from . import ast

T = TokenType

STATEMENT_VERBS = frozenset({
  "ACCEPT", "ADD", "CALL", "CLOSE", "COMPUTE", "CONTINUE", "DISPLAY",
  "EVALUATE", "EXIT", "GO", "GOBACK", "IF", "INITIALIZE", "INSPECT",
  "MOVE", "OPEN", "PERFORM", "READ", "STOP", "SUBTRACT", "WRITE",
  "DIVIDE", "MULTIPLY", "SET", "STRING", "UNSTRING",
})

# USAGE: todos guardados como DISPLAY (COMP-3 incluído), ver semantics
USAGE_WORDS = frozenset({
  "COMP", "COMPUTATIONAL", "COMP-1", "COMP-2", "COMP-3", "COMP-5",
  "COMPUTATIONAL-3", "COMPUTATIONAL-5", "BINARY", "PACKED-DECIMAL",
  "DISPLAY",
})

FIGURATIVES = {
  "ZERO": "ZERO", "ZEROS": "ZERO", "ZEROES": "ZERO",
  "SPACE": "SPACE", "SPACES": "SPACE",
  "HIGH-VALUE": "HIGH-VALUE", "HIGH-VALUES": "HIGH-VALUE",
  "LOW-VALUE": "LOW-VALUE", "LOW-VALUES": "LOW-VALUE",
  "QUOTE": "QUOTE", "QUOTES": "QUOTE",
}

CLASS_NAMES = frozenset({"NUMERIC", "ALPHABETIC"})

# NOT op -> op equivalente
NEGATED_OPS = {"=": "<>", "<>": "=", "<": ">=", ">": "<=", "<=": ">",
               ">=": "<"}

DIVISION_HEADERS = frozenset({"IDENTIFICATION", "ENVIRONMENT", "DATA",
                              "PROCEDURE"})
DATA_SECTIONS = frozenset({"FILE", "WORKING-STORAGE", "LINKAGE",
                           "LOCAL-STORAGE"})


class ParseError(Exception):
  def __init__(self, message: str, token: Token | None):
    self.token = token
    if token is not None:
      found = "fim do arquivo" if token.type is None else \
        f"'{token.value}'"
      message = (f"Linha {token.line}, coluna {token.column}: {message} "
                 f"(encontrado {found})")
    super().__init__(message)


def parse(tokens: list[Token]) -> ast.Program:
  return Parser(tokens).parse_program()


class Parser:
  def __init__(self, tokens: list[Token]):
    self.tokens = tokens
    self.pos = 0
    self.decimal_comma = False
    self.index_names: list[str] = []
    last = tokens[-1] if tokens else None
    # Token sentinela de fim de arquivo (type None)
    self.eof = Token(None, "<EOF>", last.line if last else 0,
                     last.column if last else 0)

  # -------------------------------------------------------------------
  # Utilitários de navegação
  # -------------------------------------------------------------------

  def peek(self, offset: int = 0) -> Token:
    index = self.pos + offset
    return self.tokens[index] if index < len(self.tokens) else self.eof

  def advance(self) -> Token:
    token = self.peek()
    if token is not self.eof:
      self.pos += 1
    return token

  def at_eof(self) -> bool:
    return self.pos >= len(self.tokens)

  def is_word(self, token: Token, *words: str) -> bool:
    # Palavra reservada (ou não suportada) com um dos valores dados
    return (token.type in (T.RESERVED_KEYWORD, T.UNSUPPORTED_KEYWORD)
            and token.value in words)

  def check(self, *words: str, offset: int = 0) -> bool:
    token = self.peek(offset)
    if token.type in (T.SPECIAL_CHARACTER, T.LOGICAL_OPERATOR):
      return token.value in words
    return self.is_word(token, *words)

  def accept(self, *words: str) -> Token | None:
    if self.check(*words):
      return self.advance()
    return None

  def expect(self, *words: str) -> Token:
    if self.check(*words):
      return self.advance()
    raise ParseError(f"esperado {' ou '.join(words)}", self.peek())

  def expect_name(self, what: str = "nome") -> str:
    # Nome de dado, arquivo, parágrafo ou programa. Parágrafos podem ser
    # só dígitos (NUMERIC_LITERAL).
    token = self.peek()
    if token.type in (T.IDENTIFIER, T.NUMERIC_LITERAL):
      return self.advance().value
    if token.type == T.UNSUPPORTED_KEYWORD:
      raise ParseError(f"palavra não suportada usada como {what}", token)
    raise ParseError(f"esperado {what}", token)

  def is_name(self, token: Token) -> bool:
    return token.type == T.IDENTIFIER

  def read_number(self) -> str:
    # Consome um NUMERIC_LITERAL. Com DECIMAL-POINT IS COMMA, "5,37"
    # (vírgula colada nos dois lados) é o número 5.37.
    token = self.advance()
    if self.decimal_comma and "." not in token.value:
      comma, fraction = self.peek(), self.peek(1)
      if (comma.type == T.SPECIAL_CHARACTER and comma.value == ","
          and comma.line == token.line
          and comma.column == token.column + len(token.value)
          and fraction.type == T.NUMERIC_LITERAL
          and "." not in fraction.value
          and fraction.line == comma.line
          and fraction.column == comma.column + 1):
        self.advance()
        self.advance()
        return f"{token.value}.{fraction.value}"
    return token.value

  def skip_to_period(self) -> None:
    while not self.at_eof() and not self.check("."):
      self.advance()
    self.accept(".")

  # -------------------------------------------------------------------
  # Programa e divisões
  # -------------------------------------------------------------------

  def parse_program(self) -> ast.Program:
    start = self.peek()
    program = self.parse_identification()
    program.line = start.line

    if self.check("ENVIRONMENT"):
      self.parse_environment(program)
    if self.check("DATA"):
      self.parse_data(program)
    if self.check("PROCEDURE"):
      self.parse_procedure(program)

    # END PROGRAM nome. (opcional)
    if self.check("END") and self.check("PROGRAM", offset=1):
      self.advance()
      self.advance()
      self.expect_name("nome do programa")
      self.accept(".")

    if not self.at_eof():
      raise ParseError("esperado fim do programa", self.peek())
    return program

  def parse_identification(self) -> ast.Program:
    self.expect("IDENTIFICATION")
    self.expect("DIVISION")
    self.expect(".")
    self.expect("PROGRAM-ID")
    self.expect(".")
    token = self.peek()
    if token.type == T.ALFANUMERIC_LITERAL:
      program_id = self.advance().value
    else:
      program_id = self.expect_name("nome do programa")
    self.accept(".")
    # AUTHOR, DATE-WRITTEN etc.: ignorados até a próxima divisão
    while not self.at_eof() and not self.at_division():
      self.advance()
    return ast.Program(program_id)

  def at_division(self) -> bool:
    return (self.check(*DIVISION_HEADERS)
            and self.check("DIVISION", offset=1))

  def parse_environment(self, program: ast.Program) -> None:
    self.expect("ENVIRONMENT")
    self.expect("DIVISION")
    self.expect(".")
    while not self.at_eof() and not self.at_division():
      if self.accept("CONFIGURATION", "INPUT-OUTPUT"):
        self.expect("SECTION")
        self.expect(".")
      elif self.accept("SPECIAL-NAMES"):
        self.expect(".")
        self.parse_special_names(program)
      elif self.accept("FILE-CONTROL"):
        self.expect(".")
        while self.check("SELECT"):
          program.selects.append(self.parse_select())
      else:
        # SOURCE-COMPUTER, OBJECT-COMPUTER etc.: ignorados
        self.skip_to_period()

  def parse_special_names(self, program: ast.Program) -> None:
    # Cláusulas até o ponto; só DECIMAL-POINT IS COMMA importa
    while not self.at_eof() and not self.check("."):
      if self.accept("DECIMAL-POINT"):
        self.accept("IS")
        self.expect("COMMA")
        program.decimal_comma = True
        self.decimal_comma = True
      else:
        self.advance()
    self.expect(".")

  def parse_select(self) -> ast.Select:
    line = self.expect("SELECT").line
    self.accept("OPTIONAL")
    name = self.expect_name("nome do arquivo")
    self.expect("ASSIGN")
    self.accept("TO")
    token = self.advance()
    if token.type not in (T.ALFANUMERIC_LITERAL, T.IDENTIFIER):
      raise ParseError("esperado nome externo do arquivo", token)
    select = ast.Select(name, token.value, line=line)

    while not self.check("."):
      if self.accept("ORGANIZATION"):
        self.accept("IS")
        if self.accept("LINE"):
          self.expect("SEQUENTIAL")
          select.organization = "LINE SEQUENTIAL"
        else:
          select.organization = self.expect("SEQUENTIAL", "INDEXED").value
      elif self.accept("ACCESS"):
        self.accept("MODE")
        self.accept("IS")
        self.expect("SEQUENTIAL", "DYNAMIC")
      elif self.accept("FILE"):
        self.expect("STATUS")
        self.accept("IS")
        select.file_status = self.parse_ref()
      elif self.accept("STATUS"):
        self.accept("IS")
        select.file_status = self.parse_ref()
      else:
        raise ParseError("cláusula de SELECT não suportada", self.peek())
    self.expect(".")
    return select

  def parse_data(self, program: ast.Program) -> None:
    self.expect("DATA")
    self.expect("DIVISION")
    self.expect(".")
    while not self.at_eof() and not self.at_division():
      token = self.peek()
      if not (self.check(*DATA_SECTIONS)
              and self.check("SECTION", offset=1)):
        raise ParseError("esperado seção da DATA DIVISION", token)
      section = self.advance().value
      self.expect("SECTION")
      self.expect(".")
      if section == "FILE":
        while self.check("FD", "SD"):
          program.file_descriptions.append(self.parse_fd())
      elif section == "WORKING-STORAGE":
        program.working_storage += self.parse_data_items()
      elif section == "LINKAGE":
        program.linkage += self.parse_data_items()
      else:
        raise ParseError("LOCAL-STORAGE não suportada", token)

  def parse_fd(self) -> ast.FileDescription:
    line = self.advance().line
    name = self.expect_name("nome do arquivo")
    # LABEL RECORDS, RECORD CONTAINS etc.: ignorados
    self.skip_to_period()
    return ast.FileDescription(name, self.parse_data_items(), line=line)

  def parse_data_items(self) -> list[ast.DataItem]:
    # Lê entradas de nível e monta a hierarquia pelos números de nível
    roots: list[ast.DataItem] = []
    stack: list[ast.DataItem] = []
    self.index_names = []
    while self.peek().type == T.NUMERIC_LITERAL:
      if self.peek().value == "88":
        condition = self.parse_condition_name()
        if not stack:
          raise ParseError("nível 88 sem item anterior", self.peek())
        stack[-1].conditions.append(condition)
        continue
      item = self.parse_data_entry()
      if item.level in (1, 77):
        stack = [item]
        roots.append(item)
        continue
      while stack and stack[-1].level >= item.level:
        stack.pop()
      if not stack:
        raise ParseError(f"nível {item.level:02d} sem item de grupo",
                         self.peek())
      stack[-1].children.append(item)
      stack.append(item)
    # INDEXED BY nome: o índice vira um item numérico independente
    for name in self.index_names:
      roots.append(ast.DataItem(77, name, "9(5)", "COMP", line=0))
    return roots

  def parse_condition_name(self) -> ast.ConditionName:
    # 88 NOME VALUE a [THRU b] [, c ...].
    line = self.advance().line
    name = self.expect_name("nome de condição")
    self.expect("VALUE", "VALUES")
    self.accept("IS", "ARE")
    values = []
    while not self.check("."):
      start = self.parse_value_literal()
      end = None
      if self.accept("THRU", "THROUGH"):
        end = self.parse_value_literal()
      values.append((start, end))
      self.accept(",")
    self.expect(".")
    return ast.ConditionName(name, values, line=line)

  def parse_data_entry(self) -> ast.DataItem:
    level_token = self.advance()
    level = int(level_token.value)
    if not (1 <= level <= 49 or level == 77):
      raise ParseError("número de nível inválido", level_token)

    if self.accept("FILLER"):
      name = None
    elif self.is_name(self.peek()):
      name = self.advance().value
    else:
      name = None   # FILLER implícito
    item = ast.DataItem(level, name, line=level_token.line)

    while not self.check("."):
      if self.accept("PIC", "PICTURE"):
        self.accept("IS")
        token = self.advance()
        if token.type != T.PIC_STRING:
          raise ParseError("esperado máscara da PIC", token)
        item.picture = token.value
      elif self.accept("VALUE", "VALUES"):
        self.accept("IS", "ARE")
        item.value = self.parse_value_literal()
      elif self.check("ASCENDING", "DESCENDING"):
        self.advance()
        self.accept("KEY")
        self.accept("IS")
        while self.is_name(self.peek()):
          self.advance()
      elif self.accept("INDEXED"):
        self.accept("BY")
        while self.is_name(self.peek()):
          self.index_names.append(self.advance().value)
      elif self.accept("REDEFINES"):
        item.redefines = self.expect_name("nome do item redefinido")
      elif self.accept("OCCURS"):
        token = self.advance()
        if token.type != T.NUMERIC_LITERAL:
          raise ParseError("esperado número de ocorrências", token)
        item.occurs = int(token.value)
        self.accept("TIMES")
      elif self.accept("USAGE"):
        self.accept("IS")
        item.usage = self.parse_usage()
      elif self.check(*USAGE_WORDS):
        item.usage = self.parse_usage()
      else:
        raise ParseError("cláusula de dado não suportada", self.peek())
    self.expect(".")
    return item

  def parse_usage(self) -> str:
    token = self.expect(*USAGE_WORDS)
    return "DISPLAY" if token.value == "DISPLAY" else "COMP"

  def parse_value_literal(self) -> ast.Expr:
    token = self.peek()
    if self.check("+", "-") and \
        self.peek(1).type == T.NUMERIC_LITERAL:
      sign = self.advance().value
      number = self.read_number()
      value = number if sign == "+" else "-" + number
      return ast.Literal(value, "numeric", line=token.line)
    if token.type == T.NUMERIC_LITERAL:
      return ast.Literal(self.read_number(), "numeric", line=token.line)
    if token.type == T.ALFANUMERIC_LITERAL:
      return ast.Literal(self.advance().value, "alphanumeric",
                         line=token.line)
    if self.accept("ALL"):
      # VALUE ALL '-' / VALUE ALL SPACES
      figurative = self.parse_figurative()
      if figurative is None:
        literal = self.advance()
        if literal.type != T.ALFANUMERIC_LITERAL:
          raise ParseError("esperado literal depois de ALL", literal)
        return ast.Figurative(literal.value, all=True, line=token.line)
      figurative.all = True
      return figurative
    figurative = self.parse_figurative()
    if figurative is not None:
      return figurative
    raise ParseError("esperado valor literal", token)

  # -------------------------------------------------------------------
  # PROCEDURE DIVISION
  # -------------------------------------------------------------------

  def parse_procedure(self, program: ast.Program) -> None:
    self.expect("PROCEDURE")
    self.expect("DIVISION")
    if self.accept("USING"):
      self.accept("BY")
      self.accept("REFERENCE")
      while self.is_name(self.peek()):
        program.using.append(self.parse_ref())
    self.expect(".")

    current_section: ast.Section | None = None
    current_paragraph: ast.Paragraph | None = None

    while not self.at_eof():
      token = self.peek()
      if self.check("END") and self.check("PROGRAM", offset=1):
        break
      if self.at_section_header():
        name = self.advance().value
        self.expect("SECTION")
        self.expect(".")
        current_section = ast.Section(name, line=token.line)
        current_paragraph = None
        if program.paragraphs:
          raise ParseError("SECTION depois de parágrafos fora de section",
                           token)
        program.sections.append(current_section)
      elif self.at_paragraph_header():
        name = self.advance().value
        self.expect(".")
        current_paragraph = ast.Paragraph(name, line=token.line)
        self.add_paragraph(program, current_section, current_paragraph)
      elif self.at_statement():
        if current_paragraph is None:
          current_paragraph = ast.Paragraph(None, line=token.line)
          self.add_paragraph(program, current_section, current_paragraph)
        current_paragraph.statements += self.parse_statements()
        if not self.accept("."):
          raise ParseError("esperado '.' ou comando", self.peek())
      elif self.accept("."):
        continue   # sentença vazia
      else:
        raise ParseError("esperado comando, parágrafo ou section", token)

  def add_paragraph(self, program, section, paragraph) -> None:
    if section is not None:
      section.paragraphs.append(paragraph)
    else:
      program.paragraphs.append(paragraph)

  def at_section_header(self) -> bool:
    return (self.peek().type in (T.IDENTIFIER, T.NUMERIC_LITERAL)
            and self.check("SECTION", offset=1))

  def at_paragraph_header(self) -> bool:
    return (self.peek().type in (T.IDENTIFIER, T.NUMERIC_LITERAL)
            and self.check(".", offset=1))

  def at_statement(self) -> bool:
    return self.is_word(self.peek(), *STATEMENT_VERBS)

  def parse_statements(self) -> list[ast.Statement]:
    statements = []
    while self.at_statement():
      statements.append(self.parse_statement())
    return statements

  def parse_statement(self) -> ast.Statement:
    verb = self.peek().value
    method = getattr(self, "parse_" + verb.lower().replace("-", "_"))
    return method()

  # --- comandos -------------------------------------------------------

  def parse_rounded_refs(self, node) -> list[ast.Ref]:
    refs = []
    while self.is_name(self.peek()):
      refs.append(self.parse_ref())
      if self.accept("ROUNDED"):
        node.rounded = True
    if not refs:
      raise ParseError("esperado nome de dado", self.peek())
    return refs

  def parse_conditional_blocks(self, node, first: str, attr: str,
                               not_attr: str, end_word: str) -> None:
    # [ON first stmts] [NOT [ON] first stmts] [END-xxx], com first =
    # "SIZE ERROR" ou "OVERFLOW"
    words = first.split()

    def at_clause(offset: int) -> bool:
      return all(self.check(word, offset=offset + i)
                 for i, word in enumerate(words))

    if self.check("ON") and at_clause(1):
      self.advance()
      for _ in words:
        self.advance()
      setattr(node, attr, self.parse_statements())
    negated = 1 if self.check("ON", offset=1) else 0
    if self.check("NOT") and at_clause(1 + negated):
      self.advance()
      if negated:
        self.advance()
      for _ in words:
        self.advance()
      setattr(node, not_attr, self.parse_statements())
    self.accept(end_word)

  def parse_size_error(self, node, end_word: str) -> None:
    self.parse_conditional_blocks(node, "SIZE ERROR", "on_size_error",
                                  "not_on_size_error", end_word)

  def parse_display(self) -> ast.Display:
    line = self.advance().line
    items = []
    while self.at_operand():
      items.append(self.parse_operand())
    if not items:
      raise ParseError("DISPLAY sem itens", self.peek())
    node = ast.Display(items, line=line)
    if self.check("WITH") and self.check("NO", offset=1):
      self.advance()
    if self.accept("NO"):
      self.expect("ADVANCING")
      node.no_advancing = True
    self.accept("END-DISPLAY")
    return node

  def parse_accept(self) -> ast.Accept:
    line = self.advance().line
    node = ast.Accept(self.parse_ref(), line=line)
    if self.accept("FROM"):
      node.source = self.advance().value
      if node.source in ("DATE", "DAY") and \
          self.check("YYYYMMDD", "YYYYDDD"):
        node.format = self.advance().value
    self.accept("END-ACCEPT")
    return node

  def parse_move(self) -> ast.Move:
    line = self.advance().line
    corresponding = bool(self.accept("CORRESPONDING", "CORR"))
    source = self.parse_operand()
    self.expect("TO")
    return ast.Move(source, self.parse_ref_list(),
                    corresponding=corresponding, line=line)

  def parse_add(self) -> ast.Add:
    line = self.advance().line
    node = ast.Add(self.parse_operand_list(), line=line)
    if self.accept("TO"):
      node.targets = self.parse_rounded_refs(node)
    if self.accept("GIVING"):
      node.giving = self.parse_rounded_refs(node)
    if not node.targets and not node.giving:
      raise ParseError("ADD sem TO ou GIVING", self.peek())
    self.parse_size_error(node, "END-ADD")
    return node

  def parse_subtract(self) -> ast.Subtract:
    line = self.advance().line
    node = ast.Subtract(self.parse_operand_list(), line=line)
    self.expect("FROM")
    node.targets = self.parse_rounded_refs(node)
    if self.accept("GIVING"):
      node.giving = self.parse_rounded_refs(node)
    self.parse_size_error(node, "END-SUBTRACT")
    return node

  def parse_compute(self) -> ast.Compute:
    line = self.advance().line
    targets = []
    rounded = False
    while self.is_name(self.peek()):
      targets.append(self.parse_ref())
      if self.accept("ROUNDED"):
        rounded = True
    if not targets:
      raise ParseError("COMPUTE sem destino", self.peek())
    self.expect("=", "EQUAL")
    node = ast.Compute(targets, self.parse_expr(), rounded, line=line)
    self.parse_size_error(node, "END-COMPUTE")
    return node

  def parse_multiply(self) -> ast.Multiply:
    line = self.advance().line
    node = ast.Multiply(self.parse_operand(), [], line=line)
    self.expect("BY")
    while self.at_operand():
      node.targets.append(self.parse_operand())
      if self.accept("ROUNDED"):
        node.rounded = True
    if not node.targets:
      raise ParseError("MULTIPLY sem operando depois de BY", self.peek())
    if self.accept("GIVING"):
      node.giving = self.parse_rounded_refs(node)
    elif not all(isinstance(t, ast.Ref) for t in node.targets):
      raise ParseError("MULTIPLY sem GIVING precisa de nomes de dado",
                       self.peek())
    self.parse_size_error(node, "END-MULTIPLY")
    return node

  def parse_divide(self) -> ast.Divide:
    line = self.advance().line
    first = self.parse_operand()
    if self.accept("BY"):
      node = ast.Divide(self.parse_operand(), first, line=line)
      self.expect("GIVING")
      node.giving = self.parse_rounded_refs(node)
    else:
      self.expect("INTO")
      node = ast.Divide(first, line=line)
      operands = []
      while self.at_operand():
        operands.append(self.parse_operand())
        if self.accept("ROUNDED"):
          node.rounded = True
      if not operands:
        raise ParseError("DIVIDE sem operando depois de INTO", self.peek())
      if self.accept("GIVING"):
        node.dividend = operands[0]
        node.giving = self.parse_rounded_refs(node)
      elif all(isinstance(o, ast.Ref) for o in operands):
        node.targets = operands
      else:
        raise ParseError("DIVIDE sem GIVING precisa de nomes de dado",
                         self.peek())
    if self.accept("REMAINDER"):
      node.remainder = self.parse_ref()
    self.parse_size_error(node, "END-DIVIDE")
    return node

  def parse_if(self) -> ast.If:
    line = self.advance().line
    condition = self.parse_condition()
    self.accept("THEN")
    node = ast.If(condition, self.parse_statements(), line=line)
    if self.accept("ELSE"):
      node.else_branch = self.parse_statements()
    self.accept("END-IF")
    return node

  def parse_evaluate(self) -> ast.Evaluate:
    line = self.advance().line
    subject = None if self.accept("TRUE") else self.parse_expr()
    node = ast.Evaluate(subject, [], line=line)

    while self.check("WHEN"):
      when_line = self.advance().line
      if self.accept("OTHER"):
        node.other = self.parse_statements()
        break
      objects = [self.parse_when_object(subject)]
      # WHEN a WHEN b <comandos>: agrupa os objetos
      while self.check("WHEN") and not self.check("OTHER", offset=1):
        self.advance()
        objects.append(self.parse_when_object(subject))
      node.whens.append(ast.When(objects, self.parse_statements(),
                                 line=when_line))

    self.expect("END-EVALUATE")
    return node

  def parse_when_object(self, subject):
    if subject is None:
      return self.parse_condition()
    token = self.peek()
    # WHEN [IS] [NOT] NUMERIC
    save = self.pos
    self.accept("IS")
    negated = bool(self.accept("NOT"))
    if self.check(*CLASS_NAMES):
      return ast.PartialClass(self.advance().value, negated,
                              line=token.line)
    self.pos = save
    # WHEN LESS 18, WHEN > 5 ...
    op = self.parse_relational_operator()
    if op is not None:
      return ast.PartialRelation(op, self.parse_expr(), line=token.line)
    return self.parse_expr()

  def parse_perform(self) -> ast.Perform:
    line = self.advance().line
    node = ast.Perform(line=line)

    # PERFORM nome ... (fora de linha), exceto "PERFORM n TIMES"
    token = self.peek()
    if (token.type in (T.IDENTIFIER, T.NUMERIC_LITERAL)
        and not self.check("TIMES", offset=1)):
      node.target = self.advance().value
      if self.accept("THRU", "THROUGH"):
        node.through = self.expect_name("nome de parágrafo")
      self.parse_perform_loop(node)
      return node

    self.parse_perform_loop(node)
    node.body = self.parse_statements()
    self.expect("END-PERFORM")
    return node

  def parse_perform_loop(self, node: ast.Perform) -> None:
    if self.check("WITH") or self.check("TEST"):
      self.accept("WITH")
      self.expect("TEST")
      node.test_after = self.expect("BEFORE", "AFTER").value == "AFTER"

    if self.accept("VARYING"):
      var = self.parse_ref()
      self.expect("FROM")
      start = self.parse_operand()
      self.expect("BY")
      step = self.parse_operand()
      node.varying = ast.Varying(var, start, step, line=var.line)
      self.expect("UNTIL")
      node.until = self.parse_condition()
    elif self.accept("UNTIL"):
      node.until = self.parse_condition()
    elif self.at_operand() and self.check("TIMES", offset=1):
      node.times = self.parse_operand()
      self.expect("TIMES")

  def parse_go(self) -> ast.GoTo:
    line = self.advance().line
    self.accept("TO")
    return ast.GoTo(self.expect_name("nome de parágrafo"), line=line)

  def parse_open(self) -> ast.Open:
    line = self.advance().line
    files = []
    while self.check("INPUT", "OUTPUT", "EXTEND", "I-O"):
      mode = self.advance().value
      names = 0
      while self.is_name(self.peek()):
        token = self.advance()
        files.append(ast.OpenFile(mode, token.value, line=token.line))
        names += 1
      if names == 0:
        raise ParseError(f"OPEN {mode} sem arquivo", self.peek())
    if not files:
      raise ParseError("esperado INPUT, OUTPUT, EXTEND ou I-O",
                       self.peek())
    return ast.Open(files, line=line)

  def parse_close(self) -> ast.Close:
    line = self.advance().line
    names = []
    while self.is_name(self.peek()):
      names.append(self.advance().value)
    if not names:
      raise ParseError("CLOSE sem arquivo", self.peek())
    return ast.Close(names, line=line)

  def parse_read(self) -> ast.Read:
    line = self.advance().line
    node = ast.Read(self.expect_name("nome do arquivo"), line=line)
    self.accept("NEXT")
    self.accept("RECORD")
    if self.accept("INTO"):
      node.into = self.parse_ref()
    if self.check("AT", "END") and not self.check("END-READ"):
      self.accept("AT")
      self.expect("END")
      node.at_end = self.parse_statements()
    if self.check("NOT"):
      self.advance()
      self.accept("AT")
      self.expect("END")
      node.not_at_end = self.parse_statements()
    self.accept("END-READ")
    return node

  def parse_write(self) -> ast.Write:
    line = self.advance().line
    node = ast.Write(self.expect_name("nome do registro"), line=line)
    if self.accept("FROM"):
      node.source = self.parse_ref()
    self.accept("END-WRITE")
    return node

  def parse_initialize(self) -> ast.Initialize:
    line = self.advance().line
    node = ast.Initialize(self.parse_ref_list(), line=line)
    if self.accept("REPLACING"):
      while self.check("ALPHANUMERIC", "NUMERIC", "ALPHABETIC"):
        token = self.advance()
        self.accept("DATA")
        self.expect("BY")
        node.replacing.append(
          ast.Replacing(token.value, self.parse_operand(),
                        line=token.line))
      if not node.replacing:
        raise ParseError("REPLACING sem categoria", self.peek())
    return node

  def parse_inspect(self) -> ast.Inspect:
    line = self.advance().line
    node = ast.Inspect(self.parse_operand(), line=line)
    while self.check("TALLYING", "REPLACING"):
      if self.accept("TALLYING"):
        self.parse_tallying(node)
      else:
        self.advance()
        self.parse_replacing(node)
    if not node.tallying and not node.replacing:
      raise ParseError("INSPECT precisa de TALLYING ou REPLACING",
                       self.peek())
    return node

  def parse_tallying(self, node: ast.Inspect) -> None:
    while self.is_name(self.peek()):
      counter = self.parse_ref()
      self.expect("FOR")
      while True:
        if self.accept("CHARACTERS"):
          node.tallying.append(ast.Tallying(counter, "CHARACTERS",
                                            line=counter.line))
        elif self.check("ALL", "LEADING"):
          mode = self.advance().value
          node.tallying.append(ast.Tallying(counter, mode,
                                            self.parse_operand(),
                                            line=counter.line))
        else:
          break
    if not node.tallying:
      raise ParseError("INSPECT TALLYING incompleto", self.peek())

  def parse_replacing(self, node: ast.Inspect) -> None:
    found = False
    while self.check("ALL", "LEADING", "FIRST", "CHARACTERS"):
      token = self.advance()
      pattern = None
      if token.value != "CHARACTERS":
        pattern = self.parse_operand()
      self.expect("BY")
      node.replacing.append(ast.ReplacingClause(
        token.value, pattern, self.parse_operand(), line=token.line))
      found = True
    if not found:
      raise ParseError("INSPECT REPLACING incompleto", self.peek())

  def parse_call(self) -> ast.Call:
    line = self.advance().line
    node = ast.Call(self.parse_operand(), line=line)
    if self.accept("USING"):
      # BY REFERENCE/CONTENT/VALUE (tratados como referência) e vírgulas
      while True:
        if self.accept("BY"):
          self.accept("REFERENCE", "CONTENT", "VALUE")
        if not self.at_operand():
          break
        node.using.append(self.parse_operand())
        self.accept(",")
      if not node.using:
        raise ParseError("CALL USING sem argumentos", self.peek())
    self.accept("END-CALL")
    return node

  def parse_stop(self) -> ast.StopRun:
    line = self.advance().line
    self.expect("RUN")
    return ast.StopRun(line=line)

  def parse_goback(self) -> ast.Goback:
    return ast.Goback(line=self.advance().line)

  def parse_continue(self) -> ast.Continue:
    return ast.Continue(line=self.advance().line)

  def parse_exit(self) -> ast.Exit:
    line = self.advance().line
    node = ast.Exit(line=line)
    if self.accept("PROGRAM"):
      node.program = True
    elif self.accept("PERFORM"):
      node.perform = True
      node.cycle = bool(self.accept("CYCLE"))
    elif self.accept("PARAGRAPH"):
      node.paragraph = True
    elif self.accept("SECTION"):
      node.section = True
    return node

  def parse_set(self) -> ast.Set:
    line = self.advance().line
    node = ast.Set(self.parse_ref_list(), line=line)
    if self.accept("UP"):
      node.mode = "UP"
      self.expect("BY")
      node.value = self.parse_operand()
    elif self.accept("DOWN"):
      node.mode = "DOWN"
      self.expect("BY")
      node.value = self.parse_operand()
    else:
      self.expect("TO")
      if self.accept("TRUE"):
        node.flag = True
      elif self.accept("FALSE"):
        node.flag = False
      else:
        node.value = self.parse_operand()
    return node

  def parse_unstring(self) -> ast.Unstring:
    line = self.advance().line
    source = self.parse_operand()
    self.expect("DELIMITED")
    self.expect("BY")
    delimiters = []
    while True:
      is_all = bool(self.accept("ALL"))
      delimiters.append(ast.Delimiter(self.parse_operand(), is_all,
                                      line=line))
      if not self.accept("OR"):
        break
    node = ast.Unstring(source, delimiters, [], line=line)
    self.expect("INTO")
    while self.is_name(self.peek()):
      item = ast.UnstringInto(self.parse_ref(), line=line)
      if self.accept("DELIMITER"):
        self.accept("IN")
        item.delimiter = self.parse_ref()
      if self.accept("COUNT"):
        self.accept("IN")
        item.count = self.parse_ref()
      node.into.append(item)
      self.accept(",")
    if not node.into:
      raise ParseError("UNSTRING sem destino", self.peek())
    while self.check("WITH", "POINTER", "TALLYING"):
      self.accept("WITH")
      if self.accept("POINTER"):
        node.pointer = self.parse_ref()
      else:
        self.expect("TALLYING")
        self.accept("IN")
        node.tallying = self.parse_ref()
    self.parse_conditional_blocks(node, "OVERFLOW", "on_overflow",
                                  "not_on_overflow", "END-UNSTRING")
    return node

  def parse_string(self) -> ast.StringStmt:
    line = self.advance().line
    parts = []
    while self.at_operand():
      part = ast.StringPart([], line=line)
      while self.at_operand():
        part.values.append(self.parse_operand())
      self.expect("DELIMITED")
      self.expect("BY")
      if not self.accept("SIZE"):
        part.delimiter = self.parse_operand()
      parts.append(part)
    if not parts:
      raise ParseError("STRING sem origem", self.peek())
    self.expect("INTO")
    node = ast.StringStmt(parts, self.parse_ref(), line=line)
    if self.check("WITH", "POINTER"):
      self.accept("WITH")
      self.expect("POINTER")
      node.pointer = self.parse_ref()
    self.parse_conditional_blocks(node, "OVERFLOW", "on_overflow",
                                  "not_on_overflow", "END-STRING")
    return node

  # -------------------------------------------------------------------
  # Condições
  # -------------------------------------------------------------------

  def parse_condition(self) -> ast.Condition:
    left = self.parse_and_condition()
    while self.check("OR"):
      line = self.advance().line
      left = ast.Or(left, self.parse_and_condition(), line=line)
    return left

  def parse_and_condition(self) -> ast.Condition:
    left = self.parse_not_condition()
    while self.check("AND"):
      line = self.advance().line
      left = ast.And(left, self.parse_not_condition(), line=line)
    return left

  def parse_not_condition(self) -> ast.Condition:
    if self.check("NOT"):
      line = self.advance().line
      return ast.Not(self.parse_not_condition(), line=line)
    return self.parse_simple_condition()

  def parse_simple_condition(self) -> ast.Condition:
    # "(" pode abrir uma condição ou uma expressão aritmética:
    # tenta condição primeiro e volta atrás se não der certo.
    if self.check("("):
      save = self.pos
      try:
        self.advance()
        condition = self.parse_condition()
        self.expect(")")
        if not self.at_arithmetic_continuation():
          return condition
      except ParseError:
        pass
      self.pos = save

    left = self.parse_expr()
    line = left.line

    save = self.pos
    self.accept("IS")
    negated = bool(self.accept("NOT"))
    if self.check(*CLASS_NAMES):
      class_name = self.advance().value
      return ast.ClassCondition(left, class_name, negated, line=line)
    self.pos = save

    op = self.parse_relational_operator()
    if op is None:
      if isinstance(left, ast.Ref) and not left.subscripts:
        return ast.NameCondition(left, line=line)
      raise ParseError("esperado operador relacional", self.peek())
    return ast.Relation(left, op, self.parse_expr(), line=line)

  def at_arithmetic_continuation(self) -> bool:
    # Depois de "( ... )": se vier operador, era expressão aritmética
    token = self.peek()
    if token.type == T.LOGICAL_OPERATOR:
      return True
    return self.check("IS", "NOT", "EQUAL", "GREATER", "LESS",
                      "NUMERIC", "ALPHABETIC")

  def parse_relational_operator(self) -> str | None:
    # [IS] [NOT] (= | > | < | >= | <= | EQUAL [TO] |
    #   GREATER [THAN] [OR EQUAL [TO]] | LESS [THAN] [OR EQUAL [TO]])
    save = self.pos
    self.accept("IS")
    negated = bool(self.accept("NOT"))

    op = None
    if self.accept("=", ">", "<", ">=", "<="):
      op = self.tokens[self.pos - 1].value
    elif self.accept("EQUAL"):
      self.accept("TO")
      op = "="
    elif self.check("GREATER", "LESS"):
      word = self.advance().value
      self.accept("THAN")
      op = ">" if word == "GREATER" else "<"
      if self.check("OR") and self.check("EQUAL", offset=1):
        self.advance()
        self.advance()
        self.accept("TO")
        op += "="

    if op is None:
      self.pos = save
      return None
    return NEGATED_OPS[op] if negated else op

  # -------------------------------------------------------------------
  # Expressões aritméticas
  # -------------------------------------------------------------------

  def parse_expr(self) -> ast.Expr:
    left = self.parse_term()
    while self.check("+", "-"):
      token = self.advance()
      left = ast.BinOp(token.value, left, self.parse_term(),
                       line=token.line)
    return left

  def parse_term(self) -> ast.Expr:
    left = self.parse_factor()
    while self.check("*", "/"):
      token = self.advance()
      left = ast.BinOp(token.value, left, self.parse_factor(),
                       line=token.line)
    return left

  def parse_factor(self) -> ast.Expr:
    base = self.parse_unary()
    if self.check("**"):
      token = self.advance()
      # Exponenciação associativa à direita
      return ast.BinOp("**", base, self.parse_factor(), line=token.line)
    return base

  def parse_unary(self) -> ast.Expr:
    if self.check("+", "-"):
      token = self.advance()
      operand = self.parse_unary()
      if isinstance(operand, ast.Literal) and operand.kind == "numeric" \
          and not operand.value.startswith(("+", "-")):
        # -1 vira literal com sinal
        value = operand.value if token.value == "+" else \
          "-" + operand.value
        return ast.Literal(value, "numeric", line=token.line)
      return ast.UnaryOp(token.value, operand, line=token.line)
    if self.check("("):
      self.advance()
      expr = self.parse_expr()
      self.expect(")")
      return expr
    return self.parse_operand()

  # -------------------------------------------------------------------
  # Operandos e referências
  # -------------------------------------------------------------------

  def at_signed_literal(self) -> bool:
    # "-3.5" / "+7": sinal colado no número, como em MOVE -3.5 TO X
    sign, number = self.peek(), self.peek(1)
    return (sign.type == T.LOGICAL_OPERATOR and sign.value in ("+", "-")
            and number.type == T.NUMERIC_LITERAL
            and number.line == sign.line
            and number.column == sign.column + 1)

  def at_operand(self) -> bool:
    if self.at_signed_literal():
      return True
    token = self.peek()
    if token.type in (T.IDENTIFIER, T.NUMERIC_LITERAL,
                      T.ALFANUMERIC_LITERAL):
      return True
    return self.check("FUNCTION", "LENGTH", "ALL", *FIGURATIVES)

  def parse_operand(self) -> ast.Expr:
    token = self.peek()
    if self.at_signed_literal():
      sign = self.advance().value
      number = self.read_number()
      return ast.Literal(number if sign == "+" else "-" + number,
                         "numeric", line=token.line)
    if token.type == T.NUMERIC_LITERAL:
      return ast.Literal(self.read_number(), "numeric", line=token.line)
    if token.type == T.ALFANUMERIC_LITERAL:
      self.advance()
      return ast.Literal(token.value, "alphanumeric", line=token.line)
    if self.accept("ALL"):
      # ALL 'x' ou ALL SPACES
      figurative = self.parse_figurative()
      if figurative is not None:
        figurative.all = True
        return figurative
      literal = self.advance()
      if literal.type != T.ALFANUMERIC_LITERAL:
        raise ParseError("esperado literal depois de ALL", literal)
      return ast.Figurative(literal.value, all=True, line=token.line)
    figurative = self.parse_figurative()
    if figurative is not None:
      return figurative
    if self.accept("FUNCTION"):
      return self.parse_function_call(token.line)
    if self.accept("LENGTH"):
      self.expect("OF")
      return ast.LengthOf(self.parse_ref(), line=token.line)
    if token.type == T.IDENTIFIER:
      return self.parse_ref()
    raise ParseError("esperado operando", token)

  def parse_figurative(self) -> ast.Figurative | None:
    token = self.peek()
    if self.is_word(token, *FIGURATIVES):
      self.advance()
      return ast.Figurative(FIGURATIVES[token.value], line=token.line)
    return None

  def parse_function_call(self, line: int) -> ast.FunctionCall:
    # Nomes de função intrínseca não são palavras reservadas
    name = self.advance().value
    node = ast.FunctionCall(name, line=line)
    if self.accept("("):
      while not self.check(")"):
        node.args.append(self.parse_expr())
        self.accept(",")
      self.expect(")")
    if self.check("(") and self.has_colon_before_close():
      node.refmod = self.parse_refmod()
    return node

  def parse_operand_list(self) -> list[ast.Expr]:
    operands = []
    while self.at_operand():
      operands.append(self.parse_operand())
    if not operands:
      raise ParseError("esperado operando", self.peek())
    return operands

  def parse_ref_list(self) -> list[ast.Ref]:
    refs = []
    while self.is_name(self.peek()):
      refs.append(self.parse_ref())
    if not refs:
      raise ParseError("esperado nome de dado", self.peek())
    return refs

  def parse_ref(self) -> ast.Ref:
    token = self.peek()
    if token.type != T.IDENTIFIER:
      raise ParseError("esperado nome de dado", token)
    self.advance()
    ref = ast.Ref(token.value, line=token.line)

    # NOME(i) / NOME(i j) / NOME(ini:tam) / NOME(i)(ini:tam)
    # e NOME OF GRUPO (qualificação, antes ou depois do subscrito)
    self.parse_subscripts(ref)
    while self.accept("OF", "IN"):
      ref.qualifiers.append(self.expect_name("nome do grupo"))
      self.parse_subscripts(ref)
    if self.check("(") and self.has_colon_before_close():
      ref.refmod = self.parse_refmod()
    return ref

  def parse_subscripts(self, ref: ast.Ref) -> None:
    if (self.check("(") and not self.has_colon_before_close()
        and not ref.subscripts):
      self.advance()
      while not self.check(")"):
        ref.subscripts.append(self.parse_expr())
        self.accept(",")
      self.expect(")")

  def parse_refmod(self) -> ast.RefMod:
    line = self.expect("(").line
    start = self.parse_expr()
    self.expect(":")
    length = None if self.check(")") else self.parse_expr()
    self.expect(")")
    return ast.RefMod(start, length, line=line)

  def has_colon_before_close(self) -> bool:
    # Olha à frente, a partir de "(", se há ":" no mesmo nível
    depth = 0
    offset = 0
    while True:
      token = self.peek(offset)
      if token is self.eof:
        return False
      if token.value == "(" and token.type == T.SPECIAL_CHARACTER:
        depth += 1
      elif token.value == ")" and token.type == T.SPECIAL_CHARACTER:
        depth -= 1
        if depth == 0:
          return False
      elif token.value == ":" and depth == 1:
        return True
      offset += 1
