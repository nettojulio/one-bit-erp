"""Validações comuns aos cadastros; especializações ficam em seus módulos."""

from erp.core.errors import ServiceError


def normalize_fields(data,fields):
    if set(data) != set(fields):
        raise ServiceError("Cadastro ou campos inválidos.")
    result = {key: value.strip() if isinstance(value, str) else value for key, value in data.items()}
    if not isinstance(result["name"], str) or not result["name"] or len(result["name"]) > 200:
        raise ServiceError("Informe um nome com até 200 caracteres.")
    if not isinstance(result["active"], bool):
        raise ServiceError("Situação inválida.")
    return result


def normalize_contact(data,fields):
    result = normalize_fields(data,fields)
    for key in ("email", "phone"):
        if key in result:
            if not isinstance(result[key], str) or len(result[key]) > 200:
                raise ServiceError("Contato inválido ou muito longo.")
            if key == "email" and result[key] and ("@" not in result[key] or " " in result[key]):
                raise ServiceError("Informe um e-mail válido ou deixe em branco.")
            result[key] = result[key] or None
    return result
