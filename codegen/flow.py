# Handlers de FLUXO DE CONTROLE. Dona: Parte 2.
#
# Convenções (ver tests/golden/calcmd01.c):
#   PERFORM sec     ->  sec_<NOME>();           (parágrafo: par_<NOME>())
#   PERFORM ... UNTIL c   ->  while (!(c)) { corpo }
#   PERFORM VARYING v FROM a BY b UNTIL c  ->  inicializa v, depois o laço
#                       com o incremento no fim de cada volta
#   GO TO par       ->  goto par_<NOME>;  (a própria section: goto sec_begin)
#   STOP RUN        ->  cob_stop_run();
#   GOBACK          ->  longjmp(goback_env, 1);  (subprograma)
#   CALL 'X' USING a b -> cob_call("X", n, (cob_field *[]){a, b});
#
# Condições vêm de codegen/expressions.py (cond_expr, when_condition).

from parser import ast

from .context import Context, c_string
from .expressions import cond_expr, field_ptr, num_expr, when_condition
from .program import proc_c_name
from .registry import emit_statements, handles


# ---------------------------------------------------------------------
# IF / EVALUATE
# ---------------------------------------------------------------------

@handles(ast.If)
def emit_if(ctx: Context, node: ast.If) -> None:
  with ctx.block(f"if ({cond_expr(ctx, node.condition)}) {{", footer=""):
    emit_statements(ctx, node.then_branch)
  if node.else_branch:
    with ctx.block("} else {"):
      emit_statements(ctx, node.else_branch)
  else:
    ctx.emit("}")


@handles(ast.Evaluate)
def emit_evaluate(ctx: Context, node: ast.Evaluate) -> None:
  keyword = "if"
  for when in node.whens:
    tests = [when_condition(ctx, node.subject, obj) for obj in when.objects]
    condition = " || ".join(tests)
    with ctx.block(f"{keyword} ({condition}) {{", footer=""):
      emit_statements(ctx, when.body)
    keyword = "} else if"
  if node.other is not None:
    if keyword == "if":
      # Só WHEN OTHER
      ctx.emit("{")
    else:
      ctx.emit("} else {")
    ctx.level += 1
    emit_statements(ctx, node.other)
    ctx.level -= 1
    ctx.emit("}")
  elif keyword != "if":
    ctx.emit("}")


# ---------------------------------------------------------------------
# PERFORM
# ---------------------------------------------------------------------

def procedure_order(ctx: Context) -> list[tuple[str, bool]]:
  # (nome, é section) na ordem do fonte
  program = ctx.annotated.ast
  if program.sections:
    return [(section.name, True) for section in program.sections]
  return [(paragraph.name or "ENTRY", False)
          for paragraph in program.paragraphs]


def procedure_call(ctx: Context, name: str, node) -> str:
  annotated = ctx.annotated
  if name in annotated.sections:
    return f"{proc_c_name(name, True)}();"
  if name in annotated.paragraphs:
    if annotated.ast.sections:
      raise ctx.error(f"PERFORM do parágrafo {name} dentro de uma SECTION "
                      f"não é suportado; use a section inteira", node)
    return f"{proc_c_name(name, False)}();"
  raise ctx.error(f"PERFORM de '{name}': section ou parágrafo "
                  f"inexistente", node)


def emit_perform_target(ctx: Context, node: ast.Perform) -> None:
  if node.through is None or node.through == node.target:
    ctx.emit(procedure_call(ctx, node.target, node))
    return
  names = [name for name, _ in procedure_order(ctx)]
  if node.target not in names or node.through not in names:
    raise ctx.error(f"PERFORM {node.target} THRU {node.through}: "
                    f"alvo inexistente", node)
  start, end = names.index(node.target), names.index(node.through)
  if start > end:
    raise ctx.error("PERFORM THRU com o intervalo invertido", node)
  for name in names[start:end + 1]:
    ctx.emit(procedure_call(ctx, name, node))


def emit_perform_body(ctx: Context, node: ast.Perform) -> None:
  if node.body is not None:
    # label do EXIT PERFORM CYCLE: fica antes do incremento do VARYING
    cycle = ctx.temp("cycle")
    ctx.loops.append(cycle)
    emit_statements(ctx, node.body)
    ctx.loops.pop()
    ctx.emit(f"{cycle}: ;")
  else:
    emit_perform_target(ctx, node)


@handles(ast.Perform)
def emit_perform(ctx: Context, node: ast.Perform) -> None:
  if node.target is None and node.body is None:
    raise ctx.error("PERFORM sem alvo e sem corpo", node)

  if node.times is not None:
    counter = ctx.temp("times")
    count = f"cob_num_to_int({num_expr(ctx, node.times)})"
    with ctx.block(f"for (cob_int {counter} = {count}; {counter} > 0; "
                   f"{counter}--) {{"):
      emit_perform_body(ctx, node)
    return

  if node.varying is not None:
    emit_varying(ctx, node)
    return

  if node.until is not None:
    condition = cond_expr(ctx, node.until)
    if node.test_after:
      with ctx.block("do {", footer=f"}} while (!{condition});"):
        emit_perform_body(ctx, node)
    else:
      with ctx.block(f"while (!{condition}) {{"):
        emit_perform_body(ctx, node)
    return

  if node.body is not None:
    # PERFORM ... END-PERFORM sem repetição: executa uma vez
    with ctx.block("{"):
      emit_statements(ctx, node.body)
  else:
    emit_perform_target(ctx, node)


def emit_varying(ctx: Context, node: ast.Perform) -> None:
  varying = node.varying
  if node.until is None:
    raise ctx.error("PERFORM VARYING sem UNTIL", node)
  variable = field_ptr(ctx, varying.var)
  condition = cond_expr(ctx, node.until)
  step = (f"(void)cob_store(cob_add(cob_num_from_field({variable}), "
          f"{num_expr(ctx, varying.step)}), {variable});")
  ctx.emit(f"(void)cob_store({num_expr(ctx, varying.start)}, {variable});")
  if node.test_after:
    with ctx.block("do {", footer=f"}} while (!{condition});"):
      emit_perform_body(ctx, node)
      ctx.emit(step)
  else:
    with ctx.block(f"while (!{condition}) {{"):
      emit_perform_body(ctx, node)
      ctx.emit(step)


# ---------------------------------------------------------------------
# GO TO, fim de programa, CALL
# ---------------------------------------------------------------------

@handles(ast.GoTo)
def emit_goto(ctx: Context, node: ast.GoTo) -> None:
  section = ctx.section
  if section is not None:
    if node.target == section.name:
      ctx.emit("goto sec_begin;")
      return
    if any(p.name == node.target for p in section.paragraphs):
      ctx.emit(f"goto {proc_c_name(node.target, False)};")
      return
  raise ctx.error(f"GO TO {node.target}: só é suportado para a própria "
                  f"section ou um parágrafo dela", node)


@handles(ast.StopRun)
def emit_stop_run(ctx: Context, node: ast.StopRun) -> None:
  ctx.emit("cob_stop_run();")


@handles(ast.Goback)
def emit_goback(ctx: Context, node: ast.Goback) -> None:
  if ctx.is_subprogram:
    ctx.emit("longjmp(goback_env, 1);")
  else:
    ctx.emit("cob_stop_run();")


@handles(ast.Exit)
def emit_exit(ctx: Context, node: ast.Exit) -> None:
  # EXIT sozinho não faz nada; EXIT PROGRAM sai do subprograma
  if node.program:
    if ctx.is_subprogram:
      ctx.emit("longjmp(goback_env, 1);")
  elif node.perform:
    if not ctx.loops:
      raise ctx.error("EXIT PERFORM fora de um PERFORM em linha", node)
    ctx.emit(f"goto {ctx.loops[-1]};" if node.cycle else "break;")
  elif node.paragraph:
    if ctx.paragraph is None:
      raise ctx.error("EXIT PARAGRAPH fora de um parágrafo nomeado", node)
    ctx.emit(f"goto {proc_c_name(ctx.paragraph, False)}_exit;")
  elif node.section:
    ctx.emit("goto sec_exit;")


@handles(ast.Continue)
def emit_continue(ctx: Context, node: ast.Continue) -> None:
  ctx.emit(";")


@handles(ast.Call)
def emit_call(ctx: Context, node: ast.Call) -> None:
  target = node.program
  if not (isinstance(target, ast.Literal) and target.kind == "alphanumeric"):
    raise ctx.error("CALL só é suportado com o nome do programa em "
                    "literal", node)
  name = c_string(target.value.upper())
  if node.using:
    for argument in node.using:
      if isinstance(argument, ast.Literal) and argument.kind == "numeric":
        raise ctx.error("CALL com literal numérico não suportado", node)
    args = ", ".join(field_ptr(ctx, ref) for ref in node.using)
    ctx.emit(f"cob_call({name}, {len(node.using)}, "
             f"(cob_field *[]){{{args}}});")
  else:
    ctx.emit(f"cob_call({name}, 0, NULL);")
