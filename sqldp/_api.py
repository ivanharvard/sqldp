import sqlite3
from _exceptions import *
from pathlib import Path
from typing import Sequence, Union, Mapping, Any
from utils._path import to_path

class SQLDPCursor:
    def __init__(self, rows):
        self._rows = rows
        self._i = 0
    
    def fetchone(self):
        if self._i >= len(self._rows):
            return None
        row = self._rows[self._i]
        self._i += 1
        return row
    
    def fetchall(self):
        return self._rows[:]

class SQLDPConnection(sqlite3.Connection):
    def __init__(self, db_path: Path, policy_path: Path, **kwargs):
        super().__init__(db_path, **kwargs)

        self.db_path: Path = db_path
        self.policy_path: Path = policy_path

        self.policy = load_policy(policy_path)

    def execute(
        self,
        sql: str,
        parameters: Sequence[Any] | Mapping[str, Any] = (),
        /,
    ):
        """Execute a SQLDP query with differential privacy enforcement."""
        # check if query complies with DP policy
        msg = guarantee_dp_compliance(sql, self.policy)
        if msg:
            raise SQLDPPolicyViolation(msg)

        # execute the query using the parent sqlite3.Connection
        returned = super().execute(sql, parameters)
        
        # apply differential privacy to the returned results
        return apply_dp(returned, self.policy)

def connect(db_path: Union[str, Path], policy_path: Union[str, Path], **kwargs) -> SQLDPConnection:
    """Establish a connection to a SQLDP database.

    :param db_path: Path to the SQLite database file.
    :type db_path: str | Path

    :param policy_path: Path to the .sqldp policy file.
    :type policy_path: str | Path

    :param kwargs: Additional keyword arguments for sqlite3.Connection.

    :rtype: sqlite3.Connection
    """
    return SQLDPConnection(
        db_path=to_path(db_path),
        policy_path=to_path(policy_path),
        **kwargs
    )