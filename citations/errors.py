class CitationConflict(Exception):
    """A citation request conflicts with the published citation state (HTTP 409)."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details
