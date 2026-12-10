# Cálculo de layout: AST -> AnnotatedProgram.
#
# Esta etapa só monta a tabela de símbolos e os offsets. As checagens
# (nome não declarado, alvo de PERFORM inexistente, tipos incompatíveis...)
# são da Parte 1 e entram em semantics/checks.py.

import re

from parser import ast

from .picture import PictureError, parse_picture
from .symbols import (ALPHANUMERIC, GROUP, NUMERIC, AnnotatedProgram,
                      ConditionInfo, DataItemInfo, FileInfo, SemanticError)


def c_identifier(prefix: str, name: str) -> str:
  # "WRK-VALOR-01" -> "F_WRK_VALOR_01"
  return prefix + re.sub(r"[^A-Za-z0-9]", "_", name)


class Layout:
  def __init__(self, program: ast.Program):
    self.program = program
    self.annotated = AnnotatedProgram(program, program.decimal_comma)
    self.used_c_names: dict[str, int] = {}
    self.filler_count = 0

  # -------------------------------------------------------------------

  def unique_c_name(self, prefix: str, name: str | None) -> str:
    if name is None:
      self.filler_count += 1
      name = f"FILLER_{self.filler_count}"
    base = c_identifier(prefix, name)
    count = self.used_c_names.get(base, 0) + 1
    self.used_c_names[base] = count
    return base if count == 1 else f"{base}_{count}"

  def register(self, info: DataItemInfo) -> None:
    self.annotated.all_items.append(info)
    if info.name is not None:
      self.annotated.items.setdefault(info.name, []).append(info)

  def build_item(self, item: ast.DataItem, area: str, offset: int,
                 parent: DataItemInfo | None) -> DataItemInfo:
    info = DataItemInfo(
      name=item.name, level=item.level, area=area, offset=offset, size=0,
      category=GROUP, usage=item.usage, occurs=item.occurs, parent=parent,
      initial_value=item.value, line=item.line,
      c_name=self.unique_c_name("F_", item.name))
    self.register(info)
    for condition in item.conditions:
      self.register_condition(condition, info)

    if item.children:
      # Grupo: o tamanho é a soma dos filhos (cada um com todas as
      # suas ocorrências). Filho com REDEFINES começa no mesmo offset do
      # irmão redefinido e não avança o offset.
      child_offset = offset
      end = offset
      for child in item.children:
        if child.redefines:
          target = self.find_redefined(info.children, child)
          child_info = self.build_item(child, area, target.offset, info)
          child_info.redefines = target
          end = max(end, child_info.offset + child_info.total_size)
        else:
          child_info = self.build_item(child, area, child_offset, info)
          child_offset += child_info.total_size
          end = max(end, child_offset)
        info.children.append(child_info)
      info.size = end - offset
    elif item.picture is not None:
      try:
        pic = parse_picture(item.picture, self.program.decimal_comma)
      except PictureError as error:
        raise SemanticError(str(error), item.line) from error
      info.category = pic.category
      info.size = pic.size
      info.digits = pic.digits
      info.scale = pic.scale
      info.signed = pic.signed
      info.edit_mask = pic.edit_mask
    else:
      raise SemanticError(
        f"item {item.name or 'FILLER'} sem PIC e sem filhos", item.line)

    return info

  def find_redefined(self, siblings: list[DataItemInfo],
                     item: ast.DataItem) -> DataItemInfo:
    for sibling in reversed(siblings):
      if sibling.name == item.redefines.upper():
        return sibling
    raise SemanticError(
      f"REDEFINES {item.redefines}: item não encontrado no mesmo nível",
      item.line)

  def register_condition(self, condition: ast.ConditionName,
                         item: DataItemInfo) -> None:
    name = condition.name.upper()
    if name in self.annotated.conditions:
      raise SemanticError(f"condição '{condition.name}' duplicada",
                          condition.line)
    self.annotated.conditions[name] = ConditionInfo(
      name, item, condition.values, condition.line)

  # -------------------------------------------------------------------

  def assign_strides(self, info: DataItemInfo, inherited: list[int]) -> None:
    # Só dá para calcular depois que o tamanho do item é conhecido.
    # Os strides vão do OCCURS mais externo ao mais interno.
    info.occurs_strides = inherited + ([info.size] if info.occurs else [])
    for child in info.children:
      self.assign_strides(child, info.occurs_strides)

  def build_root(self, item: ast.DataItem, area: str,
                 offset: int) -> DataItemInfo:
    info = self.build_item(item, area, offset, None)
    self.assign_strides(info, [])
    return info

  def build_area(self, items: list[ast.DataItem], area: str) -> list:
    offset = 0
    end = 0
    roots = []
    for item in items:
      if item.redefines:
        target = self.find_redefined(roots, item)
        info = self.build_root(item, area, target.offset)
        info.redefines = target
        end = max(end, info.offset + info.total_size)
      else:
        info = self.build_root(item, area, offset)
        offset += info.total_size
        end = max(end, offset)
      roots.append(info)
    self.annotated.area_sizes[area] = end
    self.annotated.roots += roots
    return roots

  def build_files(self) -> None:
    selects = {s.name: s for s in self.program.selects}
    for fd in self.program.file_descriptions:
      select = selects.get(fd.name)
      if select is None:
        raise SemanticError(f"FD {fd.name} sem SELECT", fd.line)
      area = f"file:{fd.name}"
      records = []
      size = 0
      for record in fd.records:
        # Todos os registros de um FD compartilham o mesmo buffer
        info = self.build_root(record, area, 0)
        records.append(info)
        size = max(size, info.total_size)
      self.annotated.area_sizes[area] = size
      self.annotated.roots += records
      self.annotated.files[fd.name] = FileInfo(
        fd.name, self.unique_c_name("FILE_", fd.name), select.path,
        select.organization, area, records, select.file_status)
    for select in self.program.selects:
      if select.name not in self.annotated.files:
        raise SemanticError(f"SELECT {select.name} sem FD", select.line)

  def add_special_registers(self) -> None:
    # RETURN-CODE existe sem declaração; o C dele vive no runtime
    info = DataItemInfo(
      name="RETURN-CODE", level=77, area="special", offset=0, size=4,
      category=NUMERIC, digits=4, scale=0, signed=True,
      c_name="cob_return_code", external=True)
    self.register(info)

  def build_procedure(self) -> None:
    annotated = self.annotated
    for section in self.program.sections:
      annotated.sections[section.name] = section
      for paragraph in section.paragraphs:
        if paragraph.name:
          annotated.paragraphs[paragraph.name] = (section.name, paragraph)
    for paragraph in self.program.paragraphs:
      if paragraph.name:
        annotated.paragraphs[paragraph.name] = (None, paragraph)

  def run(self) -> AnnotatedProgram:
    program = self.program
    self.build_files()
    self.build_area(program.working_storage, "working")
    self.build_area(program.linkage, "linkage")
    self.add_special_registers()
    self.annotated.using = [ref.name for ref in program.using]
    self.build_procedure()
    return self.annotated


def analyze(program: ast.Program) -> AnnotatedProgram:
  annotated = Layout(program).run()
  from .checks import check
  check(annotated)
  return annotated
