class AppError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        self.status = status
        self.detail = detail
        super().__init__(detail)


class InsufficientBalance(AppError):
    def __init__(self) -> None:
        super().__init__(409, "Недостаточно раскладов. Пополнить баланс можно в магазине.")
