"""Test parsing of TbProfiler results."""

import json
from io import StringIO

import pytest

from bonsai_libs.parse.models.base import ElementTypeResult, ParserOutput, ResultEnvelope
from bonsai_libs.parse.models.enums import AnalysisType
from bonsai_libs.parse.models.typing import LineageInformation
from bonsai_libs.parse.parsers.tbprofiler import TbProfilerParser


def test_tbprofiler_v6_parser_results(mtuberculosis_tbprofiler_v6_path):
    """Test that the TbProfilerParser produces the expected result and data types."""

    parser = TbProfilerParser()
    result = parser.parse(mtuberculosis_tbprofiler_v6_path)

    # test that result is method index
    assert isinstance(result, ParserOutput)

    # verify that parser produces what it say it should
    assert all(at in parser.produces for at in result.results.keys())

    res = result.results[AnalysisType.AMR]
    assert isinstance(res, ResultEnvelope)
    assert res.status == "parsed"

    # test parser results
    assert isinstance(res.value, ElementTypeResult)
    assert res.value.phenotypes["resistant"] == ["isoniazid", "rifampicin", "streptomycin"]
    assert "pyrazinamide" in res.value.phenotypes["susceptible"]

    res = result.results[AnalysisType.LINEAGE]
    assert isinstance(res, ResultEnvelope)
    assert res.status == "parsed"

    assert isinstance(res.value, list)
    assert isinstance(res.value[0], LineageInformation)
    assert all(0 <= lineage.fraction <= 1 for lineage in res.value)

    version = parser.get_version(mtuberculosis_tbprofiler_v6_path)
    assert version.version == "converged_who_fohm_tbdb_2024-05-08"


def test_tbprofiler_v7_parser_results(mtuberculosis_tbprofiler_v7_path):
    """Test that TbProfiler v7 results use the drug interpretation, resistance levels and lineage fractions."""

    parser = TbProfilerParser()
    result = parser.parse(mtuberculosis_tbprofiler_v7_path)

    amr = result.results[AnalysisType.AMR]
    assert amr.status == "parsed"
    assert amr.value.phenotypes["resistant"] == [
        "ethambutol",
        "isoniazid",
        "pyrazinamide",
        "rifampicin",
        "rifapentine",
    ]
    assert "bedaquiline" in amr.value.phenotypes["susceptible"]

    katg = next(v for v in amr.value.variants if v.reference_sequence == "katG")
    assert katg.phenotypes[0].resistance_level == "high"

    lineages = result.results[AnalysisType.LINEAGE].value
    assert all(0 <= lin.fraction <= 1 for lin in lineages)

    version = parser.get_version(mtuberculosis_tbprofiler_v7_path)
    assert version.version == "618cf0ff"


def test_tbprofiler_warning_only_drug_is_not_called(mtuberculosis_tbprofiler_v7_path):
    """Test that a drug whose only findings carry a warning is neither susceptible nor resistant."""

    source = json.loads(mtuberculosis_tbprofiler_v7_path.read_text())
    for entry in source["drug_resistance_interpretation"]:
        if entry["drug"] == "rifampicin":
            entry["interpretation"] = "W"

    result = TbProfilerParser().parse(StringIO(json.dumps(source)), strict=True)

    phenotypes = result.results[AnalysisType.AMR].value.phenotypes
    assert phenotypes["resistant"] == ["ethambutol", "isoniazid", "pyrazinamide", "rifapentine"]
    assert "rifampicin" not in phenotypes["susceptible"]


@pytest.mark.parametrize(
    "version,written",
    [("6.3.0", 0.98), ("6.6.3", 0.98), ("6.6.4", 98.0), ("6.7.0", 98.0), ("7.0.1", 98.0)],
)
def test_tbprofiler_lineage_fraction_scale(mtuberculosis_tbprofiler_v7_path, version, written):
    """Test that lineage fractions are rescaled from the first version that writes percentages."""

    source = json.loads(mtuberculosis_tbprofiler_v7_path.read_text())
    source["pipeline"]["software_version"] = version
    for lineage in source["lineage"]:
        lineage["fraction"] = written

    result = TbProfilerParser().parse(StringIO(json.dumps(source)), strict=True)

    lineages = result.results[AnalysisType.LINEAGE].value
    assert [lineage.fraction for lineage in lineages] == pytest.approx([0.98, 0.98])
