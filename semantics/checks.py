from parser import ast

from .resolve import resolve
from .symbols import AnnotatedProgram, SemanticError


def _line(node, default=0):
  return getattr(node, "line", default) or default


def check_ref(annotated: AnnotatedProgram, ref: ast.Ref) -> None:
  item = resolve(annotated, ref.name, ref.line, ref.qualifiers)
  strides = item.occurs_strides
  count = len(strides)
  if len(ref.subscripts) != count:
    if count == 0:
      raise SemanticError(f"'{ref.name}' não aceita subscrito", ref.line)
    raise SemanticError(
      f"'{ref.name}' tem {count} nível(is) de OCCURS, "
      f"mas recebeu {len(ref.subscripts)} subscrito(s)", ref.line)
  for subscript in ref.subscripts:
    check_expr(annotated, subscript)
  if ref.refmod:
    check_expr(annotated, ref.refmod.start)
    if ref.refmod.length is not None:
      check_expr(annotated, ref.refmod.length)


def check_expr(annotated: AnnotatedProgram, expr) -> None:
  if isinstance(expr, ast.Ref):
    check_ref(annotated, expr)
  elif isinstance(expr, ast.LengthOf):
    resolve(annotated, expr.target.name, expr.target.line,
            expr.target.qualifiers)
  elif isinstance(expr, ast.FunctionCall):
    for arg in expr.args:
      check_expr(annotated, arg)
  elif isinstance(expr, ast.BinOp):
    check_expr(annotated, expr.left)
    check_expr(annotated, expr.right)
  elif isinstance(expr, ast.UnaryOp):
    check_expr(annotated, expr.operand)


def check_condition(annotated: AnnotatedProgram, condition) -> None:
  if isinstance(condition, (ast.And, ast.Or)):
    check_condition(annotated, condition.left)
    check_condition(annotated, condition.right)
  elif isinstance(condition, ast.Not):
    check_condition(annotated, condition.operand)
  elif isinstance(condition, ast.Relation):
    check_expr(annotated, condition.left)
    check_expr(annotated, condition.right)
  elif isinstance(condition, ast.ClassCondition):
    check_expr(annotated, condition.subject)
  elif isinstance(condition, ast.NameCondition):
    name = condition.ref.name.upper()
    if name not in annotated.conditions:
      # nome comum usado como condição: tem de ser um item declarado
      raise SemanticError(f"'{condition.ref.name}' não é um nome de "
                          f"condição (nível 88)", condition.line)


def check_procedures(annotated: AnnotatedProgram) -> None:
  program = annotated.ast
  for section in program.sections:
    for paragraph in section.paragraphs:
      if paragraph.name:
        _check_statements(annotated, paragraph.statements,
                          section.name, paragraph.name)
  for paragraph in program.paragraphs:
    _check_statements(annotated, paragraph.statements, None,
                      paragraph.name)


def _check_statements(annotated: AnnotatedProgram, statements,
                      section_name, owner_paragraph) -> None:
  program = annotated.ast
  for node in statements:
    line = _line(node)
    # blocos aninhados de ON SIZE ERROR / ON OVERFLOW
    for attr in ("on_size_error", "not_on_size_error", "on_overflow",
                 "not_on_overflow"):
      block = getattr(node, attr, None)
      if block:
        _check_statements(annotated, block, section_name, owner_paragraph)
    if isinstance(node, (ast.Move, ast.Add, ast.Subtract, ast.Compute,
                         ast.Initialize, ast.Accept, ast.Display)):
      if isinstance(node, ast.Move):
        check_expr(annotated, node.source)
        for target in node.targets:
          check_ref(annotated, target)
      elif isinstance(node, ast.Accept):
        check_ref(annotated, node.target)
      elif isinstance(node, ast.Display):
        for item in node.items:
          check_expr(annotated, item)
      elif isinstance(node, ast.Add):
        for value in node.values:
          check_expr(annotated, value)
        for ref in node.targets + node.giving:
          check_ref(annotated, ref)
      elif isinstance(node, ast.Subtract):
        for value in node.values:
          check_expr(annotated, value)
        for ref in node.targets + node.giving:
          check_ref(annotated, ref)
      elif isinstance(node, ast.Compute):
        check_expr(annotated, node.expr)
        for target in node.targets:
          check_ref(annotated, target)
      elif isinstance(node, ast.Initialize):
        for target in node.targets:
          check_ref(annotated, target)
        for replacement in node.replacing:
          check_expr(annotated, replacement.value)
    elif isinstance(node, ast.If):
      check_condition(annotated, node.condition)
      _check_statements(annotated, node.then_branch, section_name, owner_paragraph)
      _check_statements(annotated, node.else_branch, section_name, owner_paragraph)
    elif isinstance(node, ast.Evaluate):
      if node.subject is not None:
        check_expr(annotated, node.subject)
      for when in node.whens:
        for obj in when.objects:
          if isinstance(obj, ast.Relation):
            check_expr(annotated, obj.left)
            check_expr(annotated, obj.right)
          elif isinstance(obj, ast.PartialRelation):
            check_expr(annotated, obj.value)
        _check_statements(annotated, when.body, section_name, owner_paragraph)
      if node.other:
        _check_statements(annotated, node.other, section_name, owner_paragraph)
    elif isinstance(node, ast.Perform):
      if node.target:
        if node.target not in annotated.paragraphs and node.target not in annotated.sections:
          raise SemanticError(f"alvo de PERFORM '{node.target}' inexistente", line)
        if not program.sections and node.target not in annotated.paragraphs:
          raise SemanticError(f"alvo de PERFORM '{node.target}' inexistente", line)
        if program.sections and node.target in annotated.paragraphs:
          target_section = annotated.paragraphs[node.target][0]
          if section_name is not None and target_section != section_name:
            raise SemanticError(
              f"PERFORM de parágrafo '{node.target}' fora da section", line)
      if node.through:
        if node.through not in annotated.paragraphs:
          raise SemanticError(f"alvo de PERFORM '{node.through}' inexistente", line)
      if node.until:
        check_condition(annotated, node.until)
      if node.times:
        check_expr(annotated, node.times)
      if node.varying:
        check_ref(annotated, node.varying.var)
        check_expr(annotated, node.varying.start)
        check_expr(annotated, node.varying.step)
      if node.body:
        _check_statements(annotated, node.body, section_name, owner_paragraph)
    elif isinstance(node, ast.GoTo):
      if node.target not in annotated.paragraphs:
        raise SemanticError(f"alvo de GO TO '{node.target}' inexistente", line)
      target_section = annotated.paragraphs[node.target][0]
      if section_name is not None and target_section != section_name:
        raise SemanticError(
          f"GO TO para parágrafo '{node.target}' fora da section", line)
    elif isinstance(node, ast.Call):
      check_expr(annotated, node.program)
      for arg in node.using:
        check_expr(annotated, arg)
    elif isinstance(node, ast.Multiply):
      check_expr(annotated, node.factor)
      for operand in node.targets:
        check_expr(annotated, operand)
      for ref in node.giving:
        check_ref(annotated, ref)
    elif isinstance(node, ast.Divide):
      check_expr(annotated, node.divisor)
      if node.dividend is not None:
        check_expr(annotated, node.dividend)
      for ref in node.targets + node.giving:
        check_ref(annotated, ref)
      if node.remainder is not None:
        check_ref(annotated, node.remainder)
    elif isinstance(node, ast.Set):
      for ref in node.targets:
        if ref.name.upper() not in annotated.conditions:
          check_ref(annotated, ref)
      if node.value is not None:
        check_expr(annotated, node.value)
    elif isinstance(node, ast.Unstring):
      check_expr(annotated, node.source)
      for delimiter in node.delimiters:
        check_expr(annotated, delimiter.value)
      for into in node.into:
        for ref in (into.target, into.count, into.delimiter):
          if ref is not None:
            check_ref(annotated, ref)
      for ref in (node.tallying, node.pointer):
        if ref is not None:
          check_ref(annotated, ref)
    elif isinstance(node, ast.StringStmt):
      for part in node.parts:
        for value in part.values:
          check_expr(annotated, value)
        if part.delimiter is not None:
          check_expr(annotated, part.delimiter)
      check_ref(annotated, node.target)
      if node.pointer is not None:
        check_ref(annotated, node.pointer)
    elif isinstance(node, ast.Open):
      for opened in node.files:
        if opened.name not in annotated.files:
          raise SemanticError(f"arquivo '{opened.name}' sem SELECT/FD", line)
    elif isinstance(node, ast.Close):
      for name in node.files:
        if name not in annotated.files:
          raise SemanticError(f"arquivo '{name}' sem SELECT/FD", line)
    elif isinstance(node, ast.Read):
      if node.file not in annotated.files:
        raise SemanticError(f"arquivo '{node.file}' sem SELECT/FD", line)
      if node.into:
        check_ref(annotated, node.into)
      _check_statements(annotated, node.at_end or [], section_name, owner_paragraph)
      _check_statements(annotated, node.not_at_end or [], section_name, owner_paragraph)
    elif isinstance(node, ast.Write):
      if node.record not in annotated.files:
        resolve_record = False
        found = False
        for file in annotated.files.values():
          if file.record.name == node.record:
            found = True
            break
        if not found:
          raise SemanticError(f"registro '{node.record}' não declarado", line)
      if node.source:
        check_ref(annotated, node.source)
    elif isinstance(node, ast.Inspect):
      check_expr(annotated, node.target)
      for tally in node.tallying:
        check_ref(annotated, tally.counter)
        if tally.pattern:
          check_expr(annotated, tally.pattern)
      for clause in node.replacing:
        if clause.pattern is not None:
          check_expr(annotated, clause.pattern)
        check_expr(annotated, clause.replacement)


def check(annotated: AnnotatedProgram) -> None:
  check_procedures(annotated)
