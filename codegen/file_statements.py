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
  for item in node.files:
    info = ctx.annotated.files.get(item.name.upper())
    if info is None:
      raise ctx.error(f"arquivo '{item.name}' sem SELECT/FD", node)
    mode = modes.get(item.mode.upper())
    if mode is None:
      raise ctx.error(f"modo OPEN '{item.mode}' não suportado", node)
    ctx.emit(f"cob_open(&{info.c_name}, {mode});")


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
