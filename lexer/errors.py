class TokenizationError(Exception):
    # Erro léxico. Guarda a posição para mensagens melhores.
    def __init__(self, message: str, line: int = 0, column: int = 0):
        self.line = line
        self.column = column
        if line:
            message = f"Linha {line}, coluna {column}: {message}"
        super().__init__(message)


class SequenceNumberAreaError(TokenizationError):
    pass


class IndicatorAreaError(TokenizationError):
    pass


class AAreaError(TokenizationError):
    pass


class BAreaError(TokenizationError):
    pass


class ProgramAreaError(TokenizationError):
    pass


class UnsupportedKeyword(TokenizationError):
    pass


class UnterminatedLiteralError(TokenizationError):
    pass


class CopybookNotFoundError(TokenizationError):
    pass
