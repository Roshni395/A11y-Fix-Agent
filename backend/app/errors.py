class ScanError(Exception):
    status_code = 500
    code = "scan_failed"


class InvalidURL(ScanError):
    status_code = 422
    code = "invalid_url"


class BlockedAddress(ScanError):
    status_code = 422
    code = "blocked_address"


class ScanTimeout(ScanError):
    status_code = 504
    code = "timeout"


class PageBlocked(ScanError):
    status_code = 502
    code = "page_blocked"


class PageUnreachable(ScanError):
    status_code = 502
    code = "unreachable"


class TLSError(ScanError):
    status_code = 502
    code = "tls_error"


class LLMNotConfigured(ScanError):
    status_code = 503
    code = "llm_not_configured"


class ReviewError(ScanError):
    status_code = 422
    code = "cannot_review"


class VerificationFailed(ScanError):
    status_code = 422
    code = "verification_failed"


class JobRunning(ScanError):
    status_code = 409
    code = "job_running"


class JobFinished(ScanError):
    status_code = 409
    code = "job_finished"


class PageHTTPError(ScanError):
    status_code = 502
    code = "http_error"
