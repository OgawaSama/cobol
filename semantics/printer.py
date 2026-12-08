# Dump da tabela de símbolos (usado por "cobol.py --symbols").

from .symbols import AnnotatedProgram, DataItemInfo


def format_symbols(annotated: AnnotatedProgram) -> str:
  lines = [f"program {annotated.ast.program_id}  "
           f"decimal_comma={annotated.decimal_comma}"]
  lines.append("areas: " + ", ".join(
    f"{area}={size}" for area, size in annotated.area_sizes.items()))
  for name, file in annotated.files.items():
    lines.append(f"file {name} -> {file.path!r} {file.organization} "
                 f"({file.c_name})")
  lines.append("")

  def show(item: DataItemInfo, depth: int) -> None:
    detail = item.category
    if item.category in ("numeric", "numeric_edited"):
      detail += f" digits={item.digits} scale={item.scale}"
      detail += " signed" if item.signed else ""
    if item.edit_mask:
      detail += f" mask={item.edit_mask!r}"
    if item.occurs:
      detail += f" occurs={item.occurs} strides={item.occurs_strides}"
    name = item.name or "FILLER"
    lines.append(f"{'  ' * depth}{item.level:02d} {name:<24} "
                 f"@{item.area}+{item.offset} size={item.size} "
                 f"{detail}  [{item.c_name}]")
    for child in item.children:
      show(child, depth + 1)

  for root in annotated.roots:
    show(root, 0)
  return "\n".join(lines)
