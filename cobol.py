# Compilador de COBOL para C.
#
# Por enquanto faz a análise léxica e sintática:
#   python cobol.py -i programa.cbl --tokens   # lista de tokens
#   python cobol.py -i programa.cbl --ast      # árvore sintática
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
from pathlib import Path

from lexer.errors import TokenizationError
from lexer.lexer import lexer
from parser import ParseError, format_ast, parse


def read_file(input_file: Path) -> str:
  with open(input_file, encoding="utf-8") as file:
    return file.read()


def format_tokens(tokens) -> str:
  lines = []
  for token in tokens:
    lines.append(f"{token.line:5}:{token.column:<3} "
                 f"{token.type.name:<20} {token.value!r}")
  return "\n".join(lines)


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
                          help="output file (default: stdout)")
  arg_parser.add_argument("-I", "--copybook-dir", action="append",
                          default=[], help="extra copybook directory")
  stage = arg_parser.add_mutually_exclusive_group()
  stage.add_argument("--tokens", action="store_true",
                     help="stop after the lexer and print the tokens")
  stage.add_argument("--ast", action="store_true",
                     help="stop after the parser and print the AST")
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
    # [TODO] semântica e geração de C; por enquanto --ast é o padrão
    write_output(format_ast(program), output_file)
    return 0
  except TokenizationError as error:
    print(f"{input_file}: erro léxico: {error}", file=sys.stderr)
  except ParseError as error:
    print(f"{input_file}: erro sintático: {error}", file=sys.stderr)
  return 1


if __name__ == "__main__":
  sys.exit(main())
