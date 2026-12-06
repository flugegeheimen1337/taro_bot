def kopecks_to_value(amount: int) -> str:
    if amount < 0:
        raise ValueError("Отрицательная сумма")
    return f"{amount // 100}.{amount % 100:02d}"


def value_to_kopecks(value: str) -> int:
    raw = value.strip()
    if raw.count(".") > 1 or not raw:
        raise ValueError("Некорректная сумма")
    rubs, _, kops = raw.partition(".")
    if not rubs.isdigit() or (kops and not kops.isdigit()):
        raise ValueError("Некорректная сумма")
    kops = (kops + "00")[:2]
    return int(rubs) * 100 + int(kops)


def format_rub(amount: int) -> str:
    return f"{amount // 100} ₽" if amount % 100 == 0 else f"{amount // 100},{amount % 100:02d} ₽"
