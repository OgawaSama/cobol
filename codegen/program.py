# Esqueleto do programa C. Dona: Parte 2.
#
# generate_c() monta o arquivo inteiro seguindo tests/golden/calcmd01.c:
#   1. #include "cobrt.h"
#   2. uma área de memória por annotated.area_sizes
#      (static uint8_t mem_working[N]; mem_file_<FD>)
#   3. um cob_field estático por item (DataItemInfo.c_name), apontando
#      para a área + offset; os literais (ctx.literal_declarations())
#      entram DEPOIS de gerar o procedimento, pois só aí são conhecidos
#   4. objetos cob_file (FileInfo.c_name) para cada FD
#   5. protótipos e funções das sections/parágrafos
#   6. init_storage(): VALUE ou zeros/espaços por item elementar
#   7. main(): cob_init(decimal_comma), init_storage, as sections em ordem,
#      cob_stop_run. Subprograma (using não vazio): função
#      int prog(cob_field **args) que aponta os campos da LINKAGE para
#      args[i]->data, registrada com cob_register (sem main).

import re

from parser import ast
from semantics import AnnotatedProgram, DataItemInfo
from semantics.symbols import (ALPHANUMERIC, GROUP, NUMERIC, NUMERIC_EDITED)

from .context import Context, c_string
from .expressions import (FIGURATIVE_CONSTANTS, figurative_constant,
                          numeric_literal)
from .registry import emit_statements

CATEGORY_CONSTANTS = {
  ALPHANUMERIC: "COB_ALNUM", NUMERIC: "COB_NUMERIC",
  NUMERIC_EDITED: "COB_NUMERIC_EDITED", GROUP: "COB_GROUP",
}


def c_suffix(name: str) -> str:
  return re.sub(r"[^A-Za-z0-9]", "_", name)


def proc_c_name(name: str, is_section: bool) -> str:
  # "0001-INSERIR-VALOR" -> "sec_0001_INSERIR_VALOR"
  return ("sec_" if is_section else "par_") + c_suffix(name)


def area_buffer(area: str) -> str:
  # "file:ARQ-X" -> "mem_file_ARQ_X"
  return "mem_" + c_suffix(area)


def in_redefines(item: DataItemInfo) -> bool:
  while item is not None:
    if item.redefines is not None:
      return True
    item = item.parent
  return False


class ProgramBuilder:
  def __init__(self, annotated: AnnotatedProgram):
    self.annotated = annotated
    self.program = annotated.ast
    self.ctx = Context(annotated)
    self.has_sections = bool(self.program.sections)
    # (nome C, nome COBOL, é section)
    self.procedures: list[tuple[str, str, bool]] = []

  # --- declarações de dados ----------------------------------------------

  def area_declarations(self) -> list[str]:
    lines = []
    for area, size in self.annotated.area_sizes.items():
      if area in ("linkage", "special"):
        continue
      lines.append(f"static uint8_t {area_buffer(area)}[{max(size, 1)}];")
    return lines

  def field_declaration(self, item: DataItemInfo) -> str:
    if item.area == "linkage":
      data = "NULL"
    else:
      data = f"{area_buffer(item.area)} + {item.offset}"
    mask = c_string(item.edit_mask) if item.edit_mask else "NULL"
    category = CATEGORY_CONSTANTS[item.category]
    return (f"static cob_field {item.c_name} = {{{data}, {item.size}, "
            f"{category}, {item.digits}, {item.scale}, "
            f"{int(item.signed)}, {mask}}};")

  def field_declarations(self) -> list[str]:
    return [self.field_declaration(item)
            for item in self.annotated.all_items if not item.external]

  def file_declarations(self) -> list[str]:
    lines = []
    for info in self.annotated.files.values():
      record = f"{info.c_name}_RECORD"
      size = self.annotated.area_sizes[info.area]
      buffer = area_buffer(info.area)
      status = "NULL"
      if info.file_status is not None:
        status = "&" + self.ctx.resolve(info.file_status).c_name
      lines.append(f"static cob_field {record} = {{{buffer}, {size}, "
                   f"COB_ALNUM, 0, 0, 0, NULL}};")
      lines.append(f"static cob_file {info.c_name} = "
                   f"{{{c_string(info.name)}, {c_string(info.path)}, "
                   f"&{record}, {status}, NULL, 0, 0}};")
    return lines

  # --- valores iniciais ---------------------------------------------------

  def occurs_counts(self, item: DataItemInfo) -> list[int]:
    # Quantidade de ocorrências por nível, do mais externo ao mais interno
    chain = []
    node = item
    while node is not None:
      if node.occurs:
        chain.append(node.occurs)
      node = node.parent
    return list(reversed(chain))

  def initial_statement(self, item: DataItemInfo, target: str) -> str:
    value = item.initial_value
    if isinstance(value, ast.Figurative):
      if value.all and value.name not in FIGURATIVE_CONSTANTS:
        # VALUE ALL "-": repete o padrão
        return f"cob_move_all(&{self.ctx.literal(value.name)}, {target});"
      return f"cob_move_fig({figurative_constant(value)}, {target});"
    if isinstance(value, ast.Literal):
      if value.kind == "numeric":
        return (f"cob_move_num({numeric_literal(self.ctx, value)}, "
                f"{target});")
      return f"cob_move(&{self.ctx.literal(value.value)}, {target});"
    if item.category in (NUMERIC, NUMERIC_EDITED):
      return f"cob_move_fig(COB_FIG_ZERO, {target});"
    return f"cob_move_fig(COB_FIG_SPACE, {target});"

  def emit_init_storage(self) -> None:
    ctx = self.ctx
    with ctx.block("static void init_storage(void) {"):
      for item in self.annotated.all_items:
        if item.external or item.area == "linkage" or item.is_group:
          continue
        if in_redefines(item):
          continue          # compartilha a área do item redefinido
        counts = self.occurs_counts(item)
        if not counts:
          ctx.emit(self.initial_statement(item, "&" + item.c_name))
          continue
        with ctx.block("{"):
          ctx.emit(f"cob_field element = {item.c_name};")
          for level, count in enumerate(counts):
            ctx.emit(f"for (int i{level} = 0; i{level} < {count}; "
                     f"i{level}++)")
          offsets = " + ".join(
            f"i{level} * {stride}"
            for level, stride in enumerate(item.occurs_strides))
          with ctx.block("{"):
            ctx.emit(f"element.data = {item.c_name}.data + {offsets};")
            ctx.emit(self.initial_statement(item, "&element"))

  # --- procedimento -------------------------------------------------------

  def collect_procedures(self) -> None:
    if self.has_sections:
      for section in self.program.sections:
        self.procedures.append(
          (proc_c_name(section.name, True), section.name, True))
    else:
      for paragraph in self.program.paragraphs:
        name = paragraph.name or "ENTRY"
        self.procedures.append((proc_c_name(name, False), name, False))

  def emit_procedures(self) -> None:
    ctx = self.ctx
    if self.has_sections:
      for section in self.program.sections:
        ctx.section = section
        with ctx.block(f"static void {proc_c_name(section.name, True)}"
                       f"(void) {{"):
          ctx.emit("sec_begin: ;")
          for paragraph in section.paragraphs:
            ctx.paragraph = paragraph.name
            if paragraph.name:
              ctx.emit(f"{proc_c_name(paragraph.name, False)}: ;")
            emit_statements(ctx, paragraph.statements)
            if paragraph.name:
              ctx.emit(f"{proc_c_name(paragraph.name, False)}_exit: ;")
          ctx.emit("sec_exit: ;")
        ctx.emit()
    else:
      for paragraph in self.program.paragraphs:
        name = paragraph.name or "ENTRY"
        # Cada parágrafo é uma função; GO TO dentro dele cai no mesmo
        # label de entrada
        ctx.section = ast.Section(name, [paragraph], line=paragraph.line)
        with ctx.block(f"static void {proc_c_name(name, False)}(void) {{"):
          ctx.emit("sec_begin: ;")
          ctx.emit(f"{proc_c_name(name, False)}: ;")
          ctx.paragraph = paragraph.name
          emit_statements(ctx, paragraph.statements)
          ctx.emit(f"{proc_c_name(name, False)}_exit: ;")
          ctx.emit("sec_exit: ;")
        ctx.emit()
    ctx.section = None

  def emit_run_all(self) -> None:
    # As sections/parágrafos rodam em ordem: cada uma "cai" na seguinte
    for c_name, _, _ in self.procedures:
      self.ctx.emit(f"{c_name}();")

  # --- entrada ---------------------------------------------------------------

  def emit_main(self) -> None:
    ctx = self.ctx
    with ctx.block("int main(void) {"):
      ctx.emit(f"cob_init({int(self.program.decimal_comma)});")
      ctx.emit("init_storage();")
      self.emit_run_all()
      ctx.emit("cob_stop_run();")
      ctx.emit("return 0;")

  def root_of(self, item: DataItemInfo) -> DataItemInfo:
    while item.parent is not None:
      item = item.parent
    return item

  def emit_subprogram(self) -> None:
    ctx = self.ctx
    program_id = c_suffix(self.program.program_id)
    ctx.emit(f"static int prog_{program_id}(cob_field **args) {{")
    ctx.level += 1
    ctx.emit("static int initialized = 0;")
    with ctx.block("if (!initialized) {"):
      ctx.emit("initialized = 1;")
      ctx.emit("init_storage();")
    for item in self.annotated.all_items:
      if item.area != "linkage":
        continue
      root = self.root_of(item)
      if root.name not in self.annotated.using:
        continue
      index = self.annotated.using.index(root.name)
      ctx.emit(f"{item.c_name}.data = args[{index}]->data + "
               f"{item.offset - root.offset};")
    with ctx.block("if (setjmp(goback_env) == 0) {"):
      self.emit_run_all()
    ctx.emit("return cob_get_return_code();")
    ctx.level -= 1
    ctx.emit("}")
    ctx.emit()
    ctx.emit("__attribute__((constructor))")
    with ctx.block(f"static void register_{program_id}(void) {{"):
      ctx.emit(f"cob_register({c_string(self.program.program_id.upper())}, "
               f"prog_{program_id});")

  # --- montagem ----------------------------------------------------------------

  def build(self) -> str:
    ctx = self.ctx
    self.collect_procedures()

    # Corpo primeiro: só depois os literais são conhecidos
    body = Context(self.annotated)
    body.literals = ctx.literals
    self.ctx = body
    ctx = body
    self.emit_init_storage()
    ctx.emit()
    self.emit_procedures()
    if ctx.is_subprogram:
      self.emit_subprogram()
    else:
      self.emit_main()
    body_text = ctx.text()

    head = ['#include "cobrt.h"']
    if ctx.is_subprogram:
      head.append("#include <setjmp.h>")
      head.append("static jmp_buf goback_env;")
    parts = ["\n".join(head), ""]
    parts += self.area_declarations() + [""]
    parts += self.field_declarations() + [""]
    parts += self.file_declarations() + [""]
    parts += ctx.literal_declarations() + [""]
    parts += [f"static void {name}(void);"
              for name, _, _ in self.procedures] + [""]
    parts.append("static void init_storage(void);")
    parts.append("")
    return "\n".join(parts) + "\n" + body_text


def generate_c(annotated: AnnotatedProgram) -> str:
  return ProgramBuilder(annotated).build()
