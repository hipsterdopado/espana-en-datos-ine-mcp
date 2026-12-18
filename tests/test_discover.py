import asyncio
import gzip
import json

import pytest

from evals import discover
from evals.discover import CASES, case_id, list_cases, main, parse_args, resolve_case


def test_case_id_muestra_dominio_tabla_y_territorio():
    assert case_id(CASES[0]) == "ipc-79181-España"
    assert case_id(CASES[3]) == "epa-72988-Andalucía"


def test_resolve_case_por_posicion():
    assert resolve_case("1") == CASES[0]
    assert resolve_case(str(len(CASES))) == CASES[-1]


def test_resolve_case_por_id_unico():
    # «population-59583-España» es único en el registro; «ipc-79181-España»
    # ya no lo es (hay 4 casos con esa tabla y territorio).
    assert resolve_case("population-59583-España") == CASES[6]


def test_resolve_case_por_tabla_unica():
    assert resolve_case("59583") == CASES[6]


def test_resolve_case_ambiguo_por_id_pide_posicion():
    with pytest.raises(ValueError, match="ambiguo"):
        resolve_case("epa-72988-Andalucía")


def test_resolve_case_ambiguo_por_tabla_pide_posicion():
    with pytest.raises(ValueError, match="varios casos"):
        resolve_case("72988")


def test_resolve_case_desconocido():
    with pytest.raises(ValueError, match="desconocido"):
        resolve_case("ipc-00000-España")


def test_parse_args_sin_case_es_recogida_completa():
    args = parse_args([])
    assert args.case is None
    assert args.list_cases is False


def test_list_cases_muestra_todos(capsys):
    list_cases()
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(CASES)
    assert lines[0].strip().startswith("1  ipc-79181-España")
    assert lines[-1].strip().startswith(f"{len(CASES)}  {case_id(CASES[-1])}")


def _fake_discover(monkeypatch, evidence):
    seen = []

    async def fake(case):
        seen.append(case)
        return dict(evidence)

    monkeypatch.setattr(discover, "discover", fake)
    return seen


def test_main_case_suelto_no_regraba(monkeypatch, capsys, tmp_path):
    seen = _fake_discover(monkeypatch, {"table_id": "79181", "result": {"ok": True}})
    monkeypatch.setattr(discover, "ROOT", tmp_path)
    assert asyncio.run(main(["--case", "1"])) == 0
    assert seen == [CASES[0]]
    assert not (tmp_path / "evals").exists()
    assert json.loads(capsys.readouterr().out)["table_id"] == "79181"


def test_main_case_suelto_acepta_id_y_tabla(monkeypatch, capsys):
    seen = _fake_discover(monkeypatch, {"table_id": "59583", "result": {"ok": True}})
    assert asyncio.run(main(["--case", "population-59583-España"])) == 0
    assert asyncio.run(main(["--case", "59583"])) == 0
    assert seen == [CASES[6], CASES[6]]
    capsys.readouterr()


def test_main_case_incompleto_no_regraba_y_falla(monkeypatch, capsys, tmp_path):
    _fake_discover(monkeypatch, {"table_id": "59583", "limit": "Sin observaciones"})
    monkeypatch.setattr(discover, "ROOT", tmp_path)
    assert asyncio.run(main(["--case", "59583"])) == 1
    assert "Extracción incompleta" in capsys.readouterr().out
    assert not (tmp_path / "evals").exists()


def test_main_case_desconocido_devuelve_2(capsys):
    assert asyncio.run(main(["--case", "no-existe"])) == 2
    assert "desconocido" in capsys.readouterr().out


def test_main_list_cases_no_ejecuta_nada(monkeypatch, capsys):
    seen = _fake_discover(monkeypatch, {"table_id": "x", "result": {}})
    assert asyncio.run(main(["--list-cases"])) == 0
    assert seen == []
    assert len(capsys.readouterr().out.splitlines()) == len(CASES)


def test_main_sin_argumentos_regraba_todo(monkeypatch, tmp_path):
    async def fake(case):
        return {"table_id": case[1], "result": {"ok": True}}

    monkeypatch.setattr(discover, "discover", fake)
    monkeypatch.setattr(discover, "ROOT", tmp_path)
    (tmp_path / "evals").mkdir()
    assert asyncio.run(main([])) == 0
    target = tmp_path / "evals" / "capabilities-evidence.json.gz"
    gathered = json.loads(gzip.decompress(target.read_bytes()))
    assert [entry["table_id"] for entry in gathered] == [case[1] for case in CASES]
