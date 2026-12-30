"""Test parsing of NTM-Profiler results."""

import json
from io import StringIO

import pytest

from bonsai_libs.parse.core.registry import hydrate_result
from bonsai_libs.parse.models.base import ParserOutput, ResultEnvelope
from bonsai_libs.parse.models.enums import (
    AnalysisSoftware,
    AnalysisType,
    ElementType,
    VariantType,
)
from bonsai_libs.parse.models.ntmprofiler import (
    NtmProfilerAmrResult,
    NtmProfilerBarcode,
    NtmProfilerGene,
    NtmProfilerSpeciesPrediction,
    NtmProfilerVariant,
)
from bonsai_libs.parse.parsers.ntmprofiler import NtmProfilerParser


def test_ntmprofiler_profile_results(mabscessus_ntmprofiler_profile_path):
    """A profile result yields species, AMR and barcode predictions."""

    parser = NtmProfilerParser()
    result = parser.parse(mabscessus_ntmprofiler_profile_path)

    assert isinstance(result, ParserOutput)
    assert all(at in parser.produces for at in result.results.keys())

    res = result.results[AnalysisType.SPECIES]
    assert isinstance(res, ResultEnvelope)
    assert res.status == "parsed"
    assert isinstance(res.value[0], NtmProfilerSpeciesPrediction)
    assert res.value[0].scientific_name == "Mycobacterium abscessus"
    assert res.value[0].ani == 98.7
    assert res.value[0].passed_qc is True

    res = result.results[AnalysisType.AMR]
    assert res.status == "parsed"
    assert isinstance(res.value, NtmProfilerAmrResult)
    assert res.value.phenotypes["resistant"] == ["amikacin", "clarithromycin"]
    assert res.value.notes == [
        "Inducible macrolide resistance possible, erm(41) T28 sequevar"
    ]

    res = result.results[AnalysisType.LINEAGE]
    assert res.status == "parsed"
    assert isinstance(res.value[0], NtmProfilerBarcode)
    assert res.value[0].id == "abscessus"
    assert res.value[0].frequency == 1.0


def test_ntmprofiler_reports_failed_taxa(mabscessus_ntmprofiler_profile_path):
    """Taxa failing QC are kept and flagged rather than dropped."""

    result = NtmProfilerParser().parse(mabscessus_ntmprofiler_profile_path)
    species = result.results[AnalysisType.SPECIES].value

    failed = [taxon for taxon in species if not taxon.passed_qc]
    assert [taxon.scientific_name for taxon in failed] == ["Mycobacterium chelonae"]
    assert failed[0].notes == ["Below ANI threshold"]


def test_ntmprofiler_parses_resistance_genes(mabscessus_ntmprofiler_profile_path):
    """Resistance genes are parsed alongside variants, unlike TB-Profiler."""

    result = NtmProfilerParser().parse(mabscessus_ntmprofiler_profile_path)
    amr = result.results[AnalysisType.AMR].value

    assert [gene.gene_symbol for gene in amr.genes] == ["erm(41)"]
    gene = amr.genes[0]
    assert isinstance(gene, NtmProfilerGene)
    assert gene.gene_state == "resistance_gene"
    assert gene.coverage == 99.4
    assert gene.passed_qc is True
    assert [phenotype.name for phenotype in gene.phenotypes] == ["clarithromycin"]
    assert gene.phenotypes[0].type == ElementType.AMR


def test_ntmprofiler_marks_failed_variants(mabscessus_ntmprofiler_profile_path):
    """Variants from fail_variants are kept and marked as not passing QC."""

    result = NtmProfilerParser().parse(mabscessus_ntmprofiler_profile_path)
    variants = result.results[AnalysisType.AMR].value.variants

    assert all(isinstance(variant, NtmProfilerVariant) for variant in variants)
    assert len(variants) == 4

    failed = [variant for variant in variants if not variant.passed_qc]
    assert [variant.hgvs_nt_change for variant in failed] == ["n.1599G>A"]

    rrl = next(variant for variant in variants if variant.hgvs_nt_change == "n.2058A>G")
    assert rrl.variant_type == VariantType.SNV
    assert rrl.reference_sequence == "rrl"
    assert rrl.frequency == 1.0
    assert [phenotype.name for phenotype in rrl.phenotypes] == ["clarithromycin"]


def test_ntmprofiler_failed_variant_drugs_are_not_called(mabscessus_ntmprofiler_profile_path):
    """A drug supported only by a failed variant is not reported as resistant."""

    result = NtmProfilerParser().parse(mabscessus_ntmprofiler_profile_path)
    amr = result.results[AnalysisType.AMR].value

    failed = [variant for variant in amr.variants if not variant.passed_qc]
    failed_drugs = {phenotype.name for variant in failed for phenotype in variant.phenotypes}

    assert failed_drugs.isdisjoint(amr.phenotypes["resistant"])


def test_ntmprofiler_species_only_has_no_amr(mabscessus_ntmprofiler_species_path):
    """A species-only result reports species but no resistance or barcode."""

    parser = NtmProfilerParser()
    result = parser.parse(mabscessus_ntmprofiler_species_path)

    res = result.results[AnalysisType.SPECIES]
    assert res.status == "parsed"
    assert res.value[0].scientific_name == "Mycobacterium gordonae"

    assert result.results[AnalysisType.AMR].status != "parsed"
    assert result.results[AnalysisType.LINEAGE].status != "parsed"


def test_ntmprofiler_resistance_survives_a_missing_result_type(
    mabscessus_ntmprofiler_profile_path,
):
    """Resistance data is kept even when the result_type discriminator is absent."""

    source = json.loads(mabscessus_ntmprofiler_profile_path.read_text())
    source.pop("result_type")

    result = NtmProfilerParser().parse(StringIO(json.dumps(source)), strict=True)
    amr = result.results[AnalysisType.AMR]

    assert amr.status == "parsed"
    assert amr.value.phenotypes["resistant"] == ["amikacin", "clarithromycin"]


def test_ntmprofiler_version_prefers_resistance_db(mabscessus_ntmprofiler_profile_path):
    """The resistance database is reported for a profile result."""

    version = NtmProfilerParser().get_version(mabscessus_ntmprofiler_profile_path)

    assert version.name == "Mycobacterium_abscessus"
    assert version.version == "7b2d55e1"


def test_ntmprofiler_version_falls_back_to_species_db(mabscessus_ntmprofiler_species_path):
    """A species-only result has no resistance database, so the species one is used."""

    version = NtmProfilerParser().get_version(mabscessus_ntmprofiler_species_path)

    assert version.name == "ntmdb"
    assert version.version == "a31f4c90"


@pytest.mark.parametrize(
    "analysis_type",
    [AnalysisType.AMR, AnalysisType.SPECIES, AnalysisType.LINEAGE],
)
def test_ntmprofiler_results_survive_hydration(mabscessus_ntmprofiler_profile_path, analysis_type):
    """Stored results hydrate back into the registered models, nested elements included."""

    result = NtmProfilerParser().parse(mabscessus_ntmprofiler_profile_path)
    value = result.results[analysis_type].value

    if isinstance(value, list):
        stored = [json.loads(item.model_dump_json()) for item in value]
    else:
        stored = json.loads(value.model_dump_json())

    hydrated = hydrate_result(
        software=AnalysisSoftware.NTMPROFILER, analysis_type=analysis_type, result=stored
    )

    assert hydrated == value
