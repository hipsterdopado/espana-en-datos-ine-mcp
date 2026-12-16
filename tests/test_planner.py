import asyncio
import gzip
import json
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app import ine, main
from app.capabilities import REGISTRY
from app.models import ClaimVerdict, QueryPlan, Verdict
from app.recipes import Unresolved, route


@pytest.mark.parametrize(("question", "capabilities", "table", "frequency"), [
    ("IPC de alimentos y bebidas no alcohólicas en Madrid",
     ("ipc.food.regional",), "79182", "Mensual"),
    ("Paro juvenil en España frente a Andalucía en 2025",
     ("epa.under25.national", "epa.under25.regional"), "72988", "Anual"),
    ("Paro de mujeres de 20 a 24 años en Andalucía",
     ("epa.women20to24.regional",), "72988", "Anual"),
    ("Población de mujeres de 25 años en Madrid",
     ("population.women25.regional",), "59238", "Trimestral"),
    ("Población de la provincia de Madrid en 2024",
     ("population.total.province",), "59589", "Trimestral"),
    ("Variación anual del precio de vivienda nueva en España",
     ("housing.new.national",), "80270", "Trimestral"),
    ("Salario medio anual de mujeres en Galicia en 2023",
     ("wages.women.regional",), "28191", "Anual"),
    ("IPC de alimentos en Cataluña",
     ("ipc.food.regional",), "79182", "Mensual"),
    ("Precio de vivienda de segunda mano en España",
     ("housing.secondhand.national",), "80270", "Trimestral"),
    ("Salario medio de hombres en Galicia",
     ("wages.men.regional",), "28191", "Anual"),
    ("¿Cuánto subió el IPC este mes?",
     ("ipc.monthly.national",), "79181", "Mensual"),
    ("Mediana salarial en España en 2023",
     ("wages.median.national",), "28191", "Anual"),
    ("Población de la provincia de Barcelona en 2024",
     ("population.total.province",), "59589", "Trimestral"),
    ("IPC de la provincia de Sevilla en 2024",
     ("ipc.general.province.annual",), "76154", "Anual"),
    ("¿Qué comunidad tiene el paro más alto?",
     ("epa.total.regional",), "72988", "Anual"),
    # Fase 2: padrón municipal, alquiler, IRAV, hipotecas y compraventas.
    ("¿Cuántos habitantes tiene el municipio de Ronda?",
     ("population.total.municipality",), "29005", "Anual"),
    ("¿Cuánto ha subido el alquiler en España?",
     ("rent.variation.national",), "59056", "Anual"),
    ("Variación anual del alquiler en Madrid",
     ("rent.variation.regional",), "59056", "Anual"),
    ("Variación anual del alquiler en la provincia de Madrid",
     ("rent.variation.province",), "59058", "Anual"),
    ("Variación anual del alquiler en el municipio de Ronda",
     ("rent.variation.municipality",), "59060", "Anual"),
    ("¿Cuál es la variación anual del índice de referencia del alquiler?",
     ("rent_reference.variation.national",), "72975", "Mensual"),
    ("¿Cuántas hipotecas se firmaron en España en 2025?",
     ("mortgages.constituted.national",), "76316", "Mensual"),
    ("¿Cuántas viviendas se vendieron en España en 2025?",
     ("sales.dwellings.national",), "49280", "Anual"),
    ("¿Cuánto creció el PIB en España?",
     ("pib.growth.yoy.national",), "67822", "Trimestral"),
    ("Crecimiento intertrimestral del PIB en España",
     ("pib.growth.quarterly.national",), "67822", "Trimestral"),
    ("PIB per cápita de España en 2025",
     ("pib.percapita.national",), "80110", "Anual"),
    ("PIB per cápita de Madrid en 2024",
     ("pib.percapita.regional",), "80110", "Anual"),
    ("¿Cómo ha evolucionado la inflación armonizada en España?",
     ("ipca.general.national",), "67256", "Mensual"),
    ("IPCA de España en 2026",
     ("ipca.general.national",), "67256", "Mensual"),
])
def test_verified_capabilities_resolve_before_mcp(question, capabilities, table, frequency):
    resolved = route(question).resolved
    assert resolved is not None
    assert resolved.capability_ids == capabilities
    assert resolved.table == table
    assert resolved.frequency == frequency


@pytest.mark.parametrize("question", [
    "Paro de mujeres menores de 25 años en Andalucía",
    "Población de mujeres de 30 años en Madrid",
    "Salario medio anual en Ceuta",
    "IPC trimestral de España",
    "Ranking del IPC en España",
    # Fase 2: desgloses y combinaciones no verificadas de los dominios nuevos.
    "Precio del alquiler por metro cuadrado en España",
    "Alquiler en el municipio de Valencia",
    "Hipotecas canceladas en España",
    "Compraventa de viviendas de segunda mano en España",
    "¿Cuánto subirá el alquiler en España?",
    "Población del municipio de Gondor en 2024",
    "PIB de Cataluña en 2024",
    "¿Cuánto creció el PIB de Cataluña?",
    "PIB total de Madrid en 2024",
    "IPCA de Madrid en 2025",
    "Compara el IPCA de España con la eurozona",
    "IPCA de Europa en 2025",
    "¿Cuánto crecerá el PIB?",
    "Predice el PIB de España",
])
def test_unverified_or_ambiguous_plans_are_rejected(question):
    with pytest.raises(Unresolved):
        route(question)


def test_models_are_strict_and_claim_verdict_is_typed():
    with pytest.raises(ValidationError):
        QueryPlan(indicator="ipc", unexpected=True)
    verdict = ClaimVerdict(claim="El IPC fue del 2 %.", verdict=Verdict.NOT_VERIFIABLE,
                           explanation="Falta territorio y periodo.")
    assert verdict.verdict == "no_verificable"


def test_application_registry_is_versioned_and_excludes_deferred_capabilities():
    assert REGISTRY.version == 2
    assert REGISTRY.evidence == "evals/capabilities-evidence.json.gz"
    public = [item for item in REGISTRY.capabilities if item.decision != "deferred"]
    assert public and all(item.filters and item.table.isdecimal() for item in public)
    # El nivel municipal es público desde la Fase 2, solo para las
    # capacidades con evidencia en vivo del padrón y del IPVA municipal.
    municipal = {item.id for item in public if item.level == "municipality"}
    assert municipal == {"population.total.municipality", "rent.variation.municipality"}


def test_invalid_plan_never_reaches_mcp(monkeypatch):
    calls = 0

    async def forbidden(intent, trace):
        nonlocal calls
        calls += 1
        raise AssertionError("El MCP no debe recibir un plan inválido")

    monkeypatch.setattr(ine, "query", forbidden)
    main.CACHE.clear()
    main.VISITS.clear()

    async def send():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            return await client.post("/api/query", json={"question": "Paro de mujeres menores de 25 años en Andalucía"})

    response = asyncio.run(send())
    assert response.json()["status"] == "unsupported"
    assert calls == 0


class EvidenceReplay:
    def __init__(self, calls):
        self.calls = iter(calls)
        self.seen = []

    async def call_tool(self, name, args):
        recorded = next(self.calls)
        assert name == recorded["tool"]
        self.seen.append(name)
        return SimpleNamespace(is_error=False,
                               content=[SimpleNamespace(type="text", text=recorded["text"])])


@pytest.mark.parametrize(("question", "table", "territory", "filter_name", "filter_value", "capability"), [
    ("IPC de alimentos y bebidas no alcohólicas en Madrid", "79182", "Madrid",
     "Grupos ECOICOP ver.2", "Alimentos y bebidas no alcohólicas", "ipc.food.regional"),
    ("Paro juvenil en España", "72988", "España",
     "Edad", "Menores de 25 años", "epa.under25.national"),
    ("Paro juvenil en Andalucía", "72988", "Andalucía",
     "Edad", "Menores de 25 años", "epa.under25.regional"),
    ("Paro de mujeres de 20 a 24 años en Andalucía", "72988", "Andalucía",
     "Edad", "De 20 a 24 años", "epa.women20to24.regional"),
    ("Población de mujeres de 25 años en Madrid", "59238", "Madrid",
     "Edad simple", "25 años", "population.women25.regional"),
    ("Población de la provincia de Madrid", "59589", "Madrid",
     "Provincias", "Madrid", "population.total.province"),
    ("Variación anual del IPC de la provincia de Madrid", "76154", "Madrid",
     "Provincias", "Madrid", "ipc.general.province.annual"),
    ("Variación anual del precio de vivienda nueva en España", "80270", "España",
     "General, vivienda nueva y de segunda mano", "Vivienda nueva", "housing.new.national"),
    ("Salario medio anual de mujeres en Galicia", "28191", "Galicia",
     "Sexo", "Mujeres", "wages.women.regional"),
    ("IPC de alimentos en Cataluña", "79182", "Cataluña",
     "Grupos ECOICOP ver.2", "Alimentos y bebidas no alcohólicas", "ipc.food.regional"),
    ("Precio de vivienda de segunda mano en España", "80270", "España",
     "General, vivienda nueva y de segunda mano", "Vivienda segunda mano", "housing.secondhand.national"),
    ("Salario medio de hombres en Galicia", "28191", "Galicia",
     "Sexo", "Hombres", "wages.men.regional"),
    ("Mediana salarial en España", "28191", "España",
     "Medidas y percentiles", "Mediana", "wages.median.national"),
    ("¿Cuánto subió el IPC este mes?", "79181", "España",
     "Tipo de dato", "Variación mensual", "ipc.monthly.national"),
    ("Población de la provincia de Barcelona", "59589", "Barcelona",
     "Provincias", "Barcelona", "population.total.province"),
    ("IPC de la provincia de Sevilla", "76154", "Sevilla",
     "Provincias", "Sevilla", "ipc.general.province.annual"),
    # Fase 2: cada caso se ejecuta contra su evidencia grabada en vivo.
    ("¿Cuántos habitantes tiene el municipio de Ronda?", "29005", "Ronda",
     "Municipios", "Ronda", "population.total.municipality"),
    ("¿Cuánto ha subido el alquiler en España?", "59056", "España",
     "Tipo de dato", "Variación anual", "rent.variation.national"),
    ("Variación anual del alquiler en Madrid", "59056", "Madrid",
     "Tipo de dato", "Variación anual", "rent.variation.regional"),
    ("Variación anual del alquiler en la provincia de Madrid", "59058", "Madrid",
     "Tipo de dato", "Variación anual", "rent.variation.province"),
    ("Variación anual del alquiler en el municipio de Ronda", "59060", "Ronda",
     "Tipo de dato", "Variación anual", "rent.variation.municipality"),
    ("¿Cuál es la variación anual del índice de referencia del alquiler?", "72975", "España",
     "Tipo de dato", "Variación anual", "rent_reference.variation.national"),
    # La evidencia se graba con los 6 últimos periodos: para una serie
    # mensual como las hipotecas, la pregunta de contrato no fija año (en
    # vivo el año se resuelve con un rango `date`; aquí se reemite la
    # grabación, que solo cubre los últimos meses).
    ("¿Cuántas hipotecas se firmaron en España?", "76316", "España",
     "Número e importe", "Número de hipotecas", "mortgages.constituted.national"),
    ("¿Cuántas viviendas se vendieron en España en 2025?", "49280", "España",
     "Régimen y estado", "General", "sales.dwellings.national"),
    ("¿Cuánto creció el PIB en España?", "67822", "España",
     "Niveles y tasas", "Variación anual", "pib.growth.yoy.national"),
    ("Crecimiento intertrimestral del PIB en España", "67822", "España",
     "Niveles y tasas", "Variación trimestral", "pib.growth.quarterly.national"),
    ("PIB per cápita de España en 2025", "80110", "España",
     "Magnitud", "Dato base", "pib.percapita.national"),
    ("PIB per cápita de Madrid en 2024", "80110", "Madrid",
     "Magnitud", "Dato base", "pib.percapita.regional"),
    ("¿Cómo ha evolucionado la inflación armonizada en España?", "67256", "España",
     "Tipo de dato", "Variación anual", "ipca.general.national"),
])
def test_candidate_contract_executes_in_mcp_order_from_official_evidence(
        question, table, territory, filter_name, filter_value, capability):
    with gzip.open(main.ROOT / REGISTRY.evidence, "rt", encoding="utf-8") as file:
        evidence = json.load(file)
    recorded = next(item for item in evidence if item["table_id"] == table
                    and item["filters"].get(filter_name) == filter_value
                    and item["territory"] == territory)
    replay = EvidenceReplay(recorded["calls"])
    intent = route(question)
    rows, source = asyncio.run(ine.fetch(replay, intent, []))
    assert replay.seen == ine.TOOLS
    assert rows
    assert source["table_id"] == table
    assert source["capability_ids"] == [capability]
