import sys, os
# append ../sqldp/ to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../sqldp/")))

from sqldp._parser import parse_policy


def test_parse_sample_policy():
    txt = open("tests/.sqldp", "r", encoding="utf-8").read()
    res = parse_policy(txt)

    # import section
    assert "import" in res
    assert res["import"]["db"] == "sqlite:///data/aids_raw.db"
    assert res["import"]["alias"] == "aids_dp"

    # policy top-level
    assert "policy" in res
    pol = res["policy"]

    # global mechanism
    assert pol.get("global", {}).get("mechanism") == "laplace"

    # epsilon strategy default
    eps = pol.get("global", {}).get("strategy", {}).get("epsilon", {})
    assert float(eps.get("default", 0)) == 1.0

    # patients table and id column type
    tables = pol.get("tables", {})
    assert "patients" in tables
    cols = tables["patients"].get("columns", {})
    assert "id" in cols
    assert cols["id"].get("type") == "INTEGER"
