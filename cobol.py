# Compilador de COBOL para C.
#
# Etapas (cada flag para a execução depois da etapa indicada):
#   python cobol.py -i programa.cbl --tokens    # lista de tokens
#   python cobol.py -i programa.cbl --ast       # árvore sintática
#   python cobol.py -i programa.cbl --symbols   # símbolos e layout
#   python cobol.py -i programa.cbl --c         # C gerado (-o arquivo.c)
#   python cobol.py -i programa.cbl -o programa # executável (usa o gcc)
#
# REGRAS DE PROJETO:
# TAB -> 2 espaços
# Evitar passar da coluna 80, 100 é limite real
# Código (nomes de funções, variáveis, classes, arquivos) em inglês;
#   comentários podem ser em português.
# Separem funções completamente diferentes com 2 \n, sub-funções
#   relacionadas com 1
# Se quiser marcar algo pra fazer dps, comenta "[TODO]" naquela seção
# Tentar não quebrar nos push, implementa uma coisa por vez e garante
#   que roda

import argparse
import sys
import tempfile
from pathlib import Path

from codegen import CodegenError, CompileError, compile_c, generate_c
from lexer.errors import TokenizationError
from lexer.lexer import lexer
from parser import ParseError, format_ast, parse
from semantics import SemanticError, analyze, format_symbols


def read_file(input_file: Path) -> str:
  with open(input_file, encoding="utf-8") as file:
    return file.read()


def format_tokens(tokens) -> str:
  lines = []
  for token in tokens:
    lines.append(f"{token.line:5}:{token.column:<3} "
                 f"{token.type.name:<20} {token.value!r}")
  return "\n".join(lines)


def translate_to_c(input_file: Path, copybook_dirs: list[str]) -> str:
  # Pipeline completo: COBOL -> C
  tokens = lexer(read_file(input_file), input_file, copybook_dirs)
  return generate_c(analyze(parse(tokens)))


def write_output(text: str, output_file: Path | None) -> None:
  if output_file is None:
    print(text)
    return
  with open(output_file, "w", encoding="utf-8") as file:
    file.write(text + "\n")
  print(f"Saída gravada em {output_file}", file=sys.stderr)


def build_arg_parser() -> argparse.ArgumentParser:
  arg_parser = argparse.ArgumentParser(description="COBOL to C compiler")
  arg_parser.add_argument("-i", "--input", default="input.cbl",
                          help="COBOL input file (default: input.cbl)")
  arg_parser.add_argument("-o", "--output",
                          help="output file: dump for --tokens/--ast/"
                               "--symbols, C file for --c, otherwise the "
                               "executable (default: program name)")
  arg_parser.add_argument("-l", "--link", action="append", default=[],
                          help="extra C source to link (e.g. a stub for an "
                               "external CALL target, or a .cbl subprogram "
                               "that is translated first); can repeat")
  arg_parser.add_argument("-I", "--copybook-dir", action="append",
                          default=[], help="extra copybook directory")
  stage = arg_parser.add_mutually_exclusive_group()
  stage.add_argument("--tokens", action="store_true",
                     help="stop after the lexer and print the tokens")
  stage.add_argument("--ast", action="store_true",
                     help="stop after the parser and print the AST")
  stage.add_argument("--symbols", action="store_true",
                     help="stop after semantic analysis and print symbols")
  stage.add_argument("--c", action="store_true", dest="emit_c",
                     help="stop after code generation and print the C")
  return arg_parser


def main(argv: list[str] | None = None) -> int:
  args = build_arg_parser().parse_args(argv)
  input_file = Path(args.input).expanduser()
  output_file = Path(args.output).expanduser() if args.output else None

  try:
    code = read_file(input_file)
  except OSError as error:
    print(f"Erro ao ler {input_file}: {error}", file=sys.stderr)
    return 1

  try:
    tokens = lexer(code, input_file, args.copybook_dir)
    if args.tokens:
      write_output(format_tokens(tokens), output_file)
      return 0

    program = parse(tokens)
    if args.ast:
      write_output(format_ast(program), output_file)
      return 0

    annotated = analyze(program)
    if args.symbols:
      write_output(format_symbols(annotated), output_file)
      return 0

    c_source = generate_c(annotated)
    if args.emit_c:
      write_output(c_source, output_file)
      return 0

    executable = output_file or Path(input_file.stem.lower())
    with tempfile.TemporaryDirectory() as directory:
      extra_sources = []
      for link in args.link:
        path = Path(link).expanduser()
        if path.suffix.lower() == ".cbl":
          c_path = Path(directory) / f"{path.stem}.c"
          c_path.write_text(translate_to_c(path, args.copybook_dir),
                            encoding="utf-8")
          path = c_path
        extra_sources.append(path)
      compile_c(c_source, executable, extra_sources)
    print(f"Executável gerado: {executable}", file=sys.stderr)
    return 0
  except TokenizationError as error:
    print(f"{input_file}: erro léxico: {error}", file=sys.stderr)
  except ParseError as error:
    print(f"{input_file}: erro sintático: {error}", file=sys.stderr)
  except SemanticError as error:
    print(f"{input_file}: erro semântico: {error}", file=sys.stderr)
  except CodegenError as error:
    print(f"{input_file}: erro de geração: {error}", file=sys.stderr)
  except NotImplementedError as error:
    print(f"{input_file}: {error}", file=sys.stderr)
  except CompileError as error:
    print(f"{input_file}: {error}", file=sys.stderr)
  return 1


if __name__ == "__main__":
  sys.exit(main())
