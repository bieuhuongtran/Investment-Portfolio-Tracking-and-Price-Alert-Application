class PortfolioError(Exception):
    pass


class ValidationError(PortfolioError, ValueError):
    pass


class DuplicateTransactionError(PortfolioError):
    pass


class InsufficientHoldingError(PortfolioError):
    pass


class MarketPriceError(PortfolioError):
    pass


class ConcurrentPortfolioUpdate(PortfolioError):
    """A portfolio changed after the caller read its version; retry safely."""


class InsufficientCashError(PortfolioError):
    pass


class PortfolioAlreadyExists(PortfolioError, ValueError):
    pass


class PortfolioStateConflict(PortfolioError, ValueError):
    pass
