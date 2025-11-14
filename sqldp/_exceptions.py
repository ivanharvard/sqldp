class SQLDPError(Exception):
    """Base class for all SQLDP exceptions."""
    pass

class SQLDPNotFoundError(SQLDPError):
    """Raised when a required SQLDP resource is not found."""
    pass

class SQLDPExhaustionError(SQLDPError):
    """Raised when the differential privacy budget is exhausted."""
    pass

class SQLDPSyntaxError(SQLDPError):
    """Raised for SQL syntax errors in SQLDP queries."""
    pass

class SQLDPValueError(SQLDPError):
    """Raised for invalid values in SQLDP operations."""
    pass

class SQLDPPolicyError(SQLDPError):
    """Raised for errors related to differential privacy policies."""
    pass

class SQLDPPolicyViolation(SQLDPPolicyError):
    """Raised when a query violates the differential privacy policy."""
    pass