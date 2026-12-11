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
