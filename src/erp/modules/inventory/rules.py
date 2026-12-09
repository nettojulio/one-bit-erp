"""Validação da contagem física, sem conversão de quantidades por float."""

from erp.core.errors import ServiceError


MAX_QUANTITY = 9223372036854775807


def count_input(quantity, reason, revision):
    if type(quantity) is not int or not 0 <= quantity <= MAX_QUANTITY:
        raise ServiceError("Quantidade contada deve ser um inteiro não negativo dentro do limite do estoque.")
    if type(revision) is not int or not 0 <= revision <= MAX_QUANTITY:
        raise ServiceError("Leitura do saldo inválida. Atualize a posição antes de contar.")
    if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 500:
        raise ServiceError("Informe justificativa entre 3 e 500 caracteres.")
    return reason.strip()
