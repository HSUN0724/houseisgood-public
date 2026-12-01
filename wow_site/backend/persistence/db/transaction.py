from functools import wraps

from backend.persistence.db.unit_of_work import UnitOfWork


class Transactional:
    """標記 service 方法的交易邊界。

    被裝飾的方法必須是某個持有 ``uow`` 屬性（``UnitOfWork``）物件的方法
    （慣例上是 service）。

    注意：此實作不支援巢狀交易，巢狀呼叫時內層會先行 commit。
    """

    def __call__(self, func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            uow: UnitOfWork = self.uow
            try:
                result = func(self, *args, **kwargs)
                uow.commit()
                return result
            except Exception:
                uow.rollback()
                raise

        return wrapper
