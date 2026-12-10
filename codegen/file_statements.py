# Handlers de ARQUIVOS e TEXTO. Dona: Parte 3.
#
# Nós a implementar, cada um com @handles(...):
#   Open, Close, Read, Write, Inspect
#
# Convenções:
#   OPEN INPUT a EXTEND b -> cob_open(&FILE_A, COB_OPEN_INPUT); ...
#   READ a INTO x AT END s1 NOT AT END s2 ->
#       if (cob_read(&FILE_A)) { cob_move(<registro>, x); s2 }
#       else { s1 }
#     (sem AT END: só o if). Comandos aninhados: emit_statements(ctx, lista)
#   WRITE reg [FROM x] -> [cob_move(x, reg);] cob_write(&FILE_A, reg);
#       O arquivo do registro vem de ctx.annotated.files (FileInfo.records).
#   INSPECT t TALLYING c FOR ALL p ->
#       cob_inspect_tally(t, COB_TALLY_ALL, p, c);
#
# Os objetos cob_file (FILE_<NOME>) são declarados por codegen/program.py.

from parser import ast  # noqa: F401
from .expressions import field_ptr
from .registry import handles, emit_statements  # noqa: F401


def file_for_record(ctx, record_name: str):
  name = record_name.upper()
  for info in ctx.annotated.files.values():
    for record in info.records:
      if record.name and record.name.upper() == name:
        return info
    if info.record.name and info.record.name.upper() == name:
      return info
  return None


def inspect_pattern_field(ctx, pattern):
  if isinstance(pattern, ast.Figurative):
    values = {"SPACE": " ", "ZERO": "0", "QUOTE": '"',
              "HIGH-VALUE": "\xff", "LOW-VALUE": "\0"}
    value = values.get(pattern.name, " ")
    return "&" + ctx.literal(value)
  return field_ptr(ctx, pattern)


@handles(ast.Open)
def emit_open(ctx, node: ast.Open):
  modes = {
    "INPUT": "COB_OPEN_INPUT",
    "OUTPUT": "COB_OPEN_OUTPUT",
    "EXTEND": "COB_OPEN_EXTEND",
    "I-O": "COB_OPEN_IO",
    "IO": "COB_OPEN_IO",
  }
  for index, item in enumerate(node.files):
    info = ctx.annotated.files.get(item.name.upper())
    if info is None:
      raise ctx.error(f"arquivo '{item.name}' sem SELECT/FD", node)
    mode = modes.get(item.mode.upper())
    if mode is None:
      raise ctx.error(f"modo OPEN '{item.mode}' não suportado", node)
    # Como o GnuCOBOL, só a falha do último arquivo aborta
    last = index == len(node.files) - 1
    function = "cob_open" if last else "cob_open_nofail"
    ctx.emit(f"{function}(&{info.c_name}, {mode});")


@handles(ast.Close)
def emit_close(ctx, node: ast.Close):
  for name in node.files:
    info = ctx.annotated.files.get(name.upper())
    if info is None:
      raise ctx.error(f"arquivo '{name}' sem SELECT/FD", node)
    ctx.emit(f"cob_close(&{info.c_name});")


@handles(ast.Read)
def emit_read(ctx, node: ast.Read):
  info = ctx.annotated.files.get(node.file.upper())
  if info is None:
    raise ctx.error(f"arquivo '{node.file}' sem SELECT/FD", node)

  if node.at_end is not None or node.not_at_end is not None:
    ctx.emit(f"if (cob_read(&{info.c_name})) {{")
    ctx.level += 1
    if node.into is not None:
      ctx.emit(f"cob_move(&{info.c_name}_RECORD, "
               f"{field_ptr(ctx, node.into)});")
    if node.not_at_end is not None:
      emit_statements(ctx, node.not_at_end)
    ctx.level -= 1
    if node.at_end is not None:
      ctx.emit("} else {")
      ctx.level += 1
      emit_statements(ctx, node.at_end)
      ctx.level -= 1
      ctx.emit("}")
    else:
      ctx.emit("}")
  else:
    with ctx.block(f"if (cob_read(&{info.c_name})) {{"):
      if node.into is not None:
        ctx.emit(f"cob_move(&{info.c_name}_RECORD, "
                 f"{field_ptr(ctx, node.into)});")


@handles(ast.Write)
def emit_write(ctx, node: ast.Write):
  info = file_for_record(ctx, node.record)
  if info is None:
    raise ctx.error(f"registro '{node.record}' não pertence a um FD", node)
  if node.source is not None:
    ctx.emit(f"cob_move({field_ptr(ctx, node.source)}, "
             f"&{info.c_name}_RECORD);")
  ctx.emit(f"cob_write(&{info.c_name}, &{info.c_name}_RECORD);")


REPLACE_MODES = {"ALL": "COB_REPLACE_ALL", "LEADING": "COB_REPLACE_LEADING",
                 "FIRST": "COB_REPLACE_FIRST",
                 "CHARACTERS": "COB_REPLACE_CHARACTERS"}


@handles(ast.Inspect)
def emit_inspect(ctx, node: ast.Inspect):
  target = field_ptr(ctx, node.target)
  for item in node.tallying:
    counter = field_ptr(ctx, item.counter)
    if item.mode == "CHARACTERS":
      ctx.emit(f"cob_inspect_tally({target}, COB_TALLY_CHARACTERS, "
               f"NULL, {counter});")
      continue
    mode = ("COB_TALLY_ALL" if item.mode == "ALL"
            else "COB_TALLY_LEADING")
    if item.pattern is None:
      raise ctx.error("INSPECT precisa de padrão", node)
    pattern = inspect_pattern_field(ctx, item.pattern)
    ctx.emit(f"cob_inspect_tally({target}, {mode}, {pattern}, {counter});")
  for clause in node.replacing:
    pattern = ("NULL" if clause.pattern is None
               else inspect_pattern_field(ctx, clause.pattern))
    replacement = inspect_pattern_field(ctx, clause.replacement)
    ctx.emit(f"cob_inspect_replace({target}, {REPLACE_MODES[clause.mode]}, "
             f"{pattern}, {replacement});")


def text_value(ctx, expr):
  # Operando de texto (campo, literal ou figurativa de um caractere)
  return inspect_pattern_field(ctx, expr)


def emit_overflow(ctx, node, flag: str):
  # Trata ON OVERFLOW / NOT ON OVERFLOW depois de UNSTRING/STRING
  if node.on_overflow is None and node.not_on_overflow is None:
    ctx.emit(f"(void){flag};")
    return
  ctx.emit(f"if ({flag}) {{")
  ctx.level += 1
  emit_statements(ctx, node.on_overflow or [])
  ctx.level -= 1
  if node.not_on_overflow is not None:
    ctx.emit("} else {")
    ctx.level += 1
    emit_statements(ctx, node.not_on_overflow)
    ctx.level -= 1
  ctx.emit("}")


@handles(ast.Unstring)
def emit_unstring(ctx, node: ast.Unstring):
  with ctx.block("{"):
    delimiters = ", ".join(
      f"{{{text_value(ctx, d.value)}, {int(d.all)}}}"
      for d in node.delimiters)
    ctx.emit(f"const cob_delim delims[] = {{{delimiters}}};")
    targets = ", ".join(field_ptr(ctx, i.target) for i in node.into)
    counts = ", ".join(field_ptr(ctx, i.count) if i.count else "NULL"
                       for i in node.into)
    delimiter_fields = ", ".join(
      field_ptr(ctx, i.delimiter) if i.delimiter else "NULL"
      for i in node.into)
    ctx.emit(f"cob_field *targets[] = {{{targets}}};")
    ctx.emit(f"cob_field *counts[] = {{{counts}}};")
    ctx.emit(f"cob_field *delimiter_fields[] = {{{delimiter_fields}}};")
    tallying = field_ptr(ctx, node.tallying) if node.tallying else "NULL"
    pointer = field_ptr(ctx, node.pointer) if node.pointer else "NULL"
    ctx.emit(f"int overflow = cob_unstring({text_value(ctx, node.source)}, "
             f"{len(node.delimiters)}, delims, {len(node.into)}, targets, "
             f"counts, delimiter_fields, {tallying}, {pointer});")
    emit_overflow(ctx, node, "overflow")


@handles(ast.StringStmt)
def emit_string(ctx, node: ast.StringStmt):
  with ctx.block("{"):
    parts = []
    for part in node.parts:
      delimiter = ("NULL" if part.delimiter is None
                   else text_value(ctx, part.delimiter))
      for value in part.values:
        parts.append(f"{{{text_value(ctx, value)}, {delimiter}}}")
    ctx.emit(f"const cob_string_part parts[] = {{{', '.join(parts)}}};")
    pointer = field_ptr(ctx, node.pointer) if node.pointer else "NULL"
    ctx.emit(f"int overflow = cob_string({len(parts)}, parts, "
             f"{field_ptr(ctx, node.target)}, {pointer});")
    emit_overflow(ctx, node, "overflow")
