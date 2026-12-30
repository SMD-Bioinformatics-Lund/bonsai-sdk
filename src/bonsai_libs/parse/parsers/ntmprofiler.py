"""Parse NTM-Profiler result."""

from typing import Any, Sequence

from bonsai_libs.parse.core.base import BaseParser
from bonsai_libs.parse.core.envelope import run_as_envelope
from bonsai_libs.parse.core.registry import register_parser
from bonsai_libs.parse.exceptions import AbsentResultError
from bonsai_libs.parse.io.json import read_json
from bonsai_libs.parse.io.types import StreamOrPath
from bonsai_libs.parse.models.base import ParseImplOut, PhenotypeInfo, SoupVersion
from bonsai_libs.parse.models.enums import (
    AnalysisSoftware,
    AnalysisType,
    AnnotationType,
    ElementAmrSubtype,
    ElementType,
    SoupType,
    VariantSubType,
    VariantType,
)
from bonsai_libs.parse.models.ntmprofiler import (
    NtmProfilerAmrResult,
    NtmProfilerBarcode,
    NtmProfilerGene,
    NtmProfilerSpeciesPrediction,
    NtmProfilerVariant,
)

from .utils import get_db_version

NTMPROFILER = AnalysisSoftware.NTMPROFILER
PROFILE_RESULT = "Profile"
RESISTANCE_KEYS = ("dr_variants", "dr_genes", "other_variants", "other_genes", "fail_variants")
DRUG_RESISTANCE_ANNOTATION = "drug_resistance"
SV_LENGTH = 50


def _parse_phenotypes(annotations: list[dict[str, Any]]) -> list[PhenotypeInfo]:
    """Convert drug resistance annotations into the standard phenotype format."""
    phenotypes: list[PhenotypeInfo] = []
    for annotation in annotations:
        if annotation.get("type") != DRUG_RESISTANCE_ANNOTATION:
            continue
        comment = annotation.get("comment")
        phenotypes.append(
            PhenotypeInfo(
                name=annotation["drug"],
                type=ElementType.AMR,
                resistance_level=(annotation.get("resistance_level") or "").lower() or None,
                reference=[] if not comment else [comment],
                annotation_type=AnnotationType.TOOL,
                annotation_author=NTMPROFILER.value,
                note=annotation.get("confidence"),
                source=annotation.get("source"),
            )
        )
    return phenotypes


def _variant_classification(ref_nt: str, alt_nt: str, is_sv: bool) -> tuple[str, str]:
    """Classify a variant by the length change between its alleles."""
    var_len = abs(len(ref_nt) - len(alt_nt))
    if is_sv or var_len >= SV_LENGTH:
        var_type = VariantType.SV
    elif 1 < var_len < SV_LENGTH:
        var_type = VariantType.INDEL
    else:
        var_type = VariantType.SNV

    if len(ref_nt) == len(alt_nt):
        var_sub_type = VariantSubType.SUBSTITUTION
    elif len(ref_nt) > len(alt_nt):
        var_sub_type = VariantSubType.DELETION
    else:
        var_sub_type = VariantSubType.INSERTION

    return var_type, var_sub_type


def _variant_caller(pred: dict[str, Any]) -> str | None:
    """Find the variant caller used by the pipeline."""
    for prog in (pred.get("pipeline") or {}).get("software") or []:
        if (prog.get("process") or "").lower() == "variant_calling":
            return prog.get("software")
    return None


def _parse_variants(pred: dict[str, Any]) -> Sequence[NtmProfilerVariant]:
    """Get resistance variants from an NTM-Profiler result.

    NTM-Profiler reports known resistance variants in ``dr_variants``, variants in
    resistance genes that are not in the database in ``other_variants``, and variants
    failing the tool's own filters in ``fail_variants``.
    """
    method = _variant_caller(pred)
    results: list[NtmProfilerVariant] = []
    var_id = 1
    for result_type in ("dr_variants", "other_variants", "fail_variants"):
        passed_qc = result_type != "fail_variants"
        for hit in pred.get(result_type) or []:
            ref_nt = hit.get("ref") or ""
            alt_nt = hit.get("alt") or ""
            var_type, var_sub_type = _variant_classification(ref_nt, alt_nt, bool(hit.get("sv")))

            results.append(
                NtmProfilerVariant(
                    id=var_id,
                    variant_type=var_type,
                    variant_subtype=var_sub_type,
                    phenotypes=_parse_phenotypes(hit.get("annotation") or []),
                    reference_sequence=hit.get("gene_name") or hit.get("gene_id"),
                    accession=hit.get("feature_id"),
                    start=int(hit["pos"]),
                    end=int(hit["pos"]) + len(alt_nt),
                    ref_nt=ref_nt,
                    alt_nt=alt_nt,
                    variant_effect=hit.get("type"),
                    hgvs_nt_change=hit.get("nucleotide_change"),
                    hgvs_aa_change=hit.get("protein_change"),
                    depth=hit.get("depth"),
                    frequency=hit.get("freq"),
                    method=method,
                    passed_qc=passed_qc,
                )
            )
            var_id += 1

    return sorted(results, key=lambda v: (v.reference_sequence or "", v.start))


def _parse_genes(pred: dict[str, Any]) -> Sequence[NtmProfilerGene]:
    """Get resistance genes from an NTM-Profiler result."""
    genes: list[NtmProfilerGene] = []
    for result_type in ("dr_genes", "other_genes"):
        for hit in pred.get(result_type) or []:
            genes.append(
                NtmProfilerGene(
                    gene_symbol=hit.get("gene_name") or hit.get("gene_id"),
                    accession=hit.get("gene_id"),
                    element_type=ElementType.AMR,
                    element_subtype=ElementAmrSubtype.AMR,
                    coverage=hit.get("coverage"),
                    gene_state=hit.get("type"),
                    passed_qc=hit.get("filter") == "pass" if hit.get("filter") else None,
                    phenotypes=_parse_phenotypes(hit.get("annotation") or []),
                )
            )
    return sorted(genes, key=lambda g: g.gene_symbol or "")


def _get_sr_profile(
    variants: Sequence[NtmProfilerVariant], genes: Sequence[NtmProfilerGene]
) -> dict[str, list[str]]:
    """Build the susceptibility/resistance profile from the called determinants.

    NTM-Profiler reports no drug panel, so only drugs with a resistance determinant
    can be listed. Susceptible is left empty rather than inferred, since the panel
    depends on the species-specific resistance database.
    """
    resistant: set[str] = set()
    for variant in variants:
        if variant.passed_qc is False:
            continue
        resistant.update(phenotype.name for phenotype in variant.phenotypes)
    for gene in genes:
        resistant.update(phenotype.name for phenotype in gene.phenotypes)

    return {"susceptible": [], "resistant": sorted(resistant)}


def _to_amr_result(pred: dict[str, Any]) -> NtmProfilerAmrResult:
    """Transpose a profile result into an AMR object.

    A species-only result carries none of the resistance sections. Those are checked
    alongside ``result_type`` so that resistance data is never dropped on the strength
    of the discriminator alone.
    """
    is_profile = pred.get("result_type") == PROFILE_RESULT or any(
        pred.get(key) for key in RESISTANCE_KEYS
    )
    if not is_profile:
        raise AbsentResultError("NTM-Profiler reported no resistance profile for this species.")

    variants = _parse_variants(pred)
    genes = _parse_genes(pred)
    if not variants and not genes:
        raise AbsentResultError("No resistance determinants identified.")

    return NtmProfilerAmrResult(
        phenotypes=_get_sr_profile(variants, genes),
        genes=genes,
        variants=variants,
        notes=[str(note) for note in pred.get("notes") or [] if note],
    )


def _to_species_result(pred: dict[str, Any]) -> list[NtmProfilerSpeciesPrediction]:
    """Transpose the called taxa into species prediction objects."""
    predictions: list[NtmProfilerSpeciesPrediction] = []
    for key, passed_qc in (("taxa", True), ("qc_fail_taxa", False)):
        for taxon in pred.get(key) or []:
            predictions.append(
                NtmProfilerSpeciesPrediction(
                    scientific_name=taxon["species"],
                    ani=taxon.get("ani"),
                    abundance=taxon.get("abundance"),
                    relative_abundance=taxon.get("relative_abundance"),
                    coverage=taxon.get("coverage"),
                    accession=taxon.get("accession"),
                    prediction_method=taxon.get("prediction_method"),
                    passed_qc=passed_qc,
                    notes=[str(note) for note in taxon.get("notes") or [] if note],
                )
            )
    return predictions


def _to_barcode_result(pred: dict[str, Any]) -> list[NtmProfilerBarcode]:
    """Transpose the barcode calls into lineage objects."""
    return [
        NtmProfilerBarcode(
            id=hit["id"],
            frequency=hit.get("frequency"),
            info=hit.get("info") or [],
            support=hit.get("support") or [],
        )
        for hit in pred.get("barcode") or []
    ]


@register_parser(NTMPROFILER)
class NtmProfilerParser(BaseParser):
    """NTM-Profiler parser."""

    software = NTMPROFILER
    parser_name = "NtmProfilerParser"
    parser_version = 1
    schema_version = 1

    produces = {AnalysisType.SPECIES, AnalysisType.AMR, AnalysisType.LINEAGE}

    def _parse_impl(
        self, source: StreamOrPath, *, want: set[AnalysisType], **kwargs: Any
    ) -> ParseImplOut:
        """Perform the bulk parsing."""

        data = read_json(source)

        out: dict[AnalysisType, Any] = {}
        base_meta = {"parser": self.parser_name, "software": self.software}

        if AnalysisType.SPECIES in want:
            self.log_info("Parsing species results")
            out[AnalysisType.SPECIES] = run_as_envelope(
                analysis_name=AnalysisType.SPECIES,
                fn=lambda: _to_species_result(data),
                reason_if_absent="No species identified.",
                reason_if_empty="No findings",
                meta=base_meta,
                logger=self.logger,
            )

        if AnalysisType.AMR in want:
            self.log_info("Parsing AMR results")
            out[AnalysisType.AMR] = run_as_envelope(
                analysis_name=AnalysisType.AMR,
                fn=lambda: _to_amr_result(data),
                reason_if_absent="No resistance determinants identified.",
                reason_if_empty="No findings",
                meta=base_meta,
                logger=self.logger,
            )

        if AnalysisType.LINEAGE in want:
            self.log_info("Parsing barcode results")
            out[AnalysisType.LINEAGE] = run_as_envelope(
                analysis_name=AnalysisType.LINEAGE,
                fn=lambda: _to_barcode_result(data),
                reason_if_absent="No sub-species barcode identified.",
                reason_if_empty="No findings",
                meta=base_meta,
                logger=self.logger,
            )

        return out

    def get_version(self, source: StreamOrPath) -> SoupVersion | None:
        """Extract the database version from the result.

        NTM-Profiler records a species database and, for a profile result, the
        species-specific resistance database. The resistance database is reported
        when present, since it determines the resistance calls.
        """
        pipeline = read_json(source).get("pipeline") or {}
        db = pipeline.get("resistance_db_version") or pipeline.get("species_db_version")

        if not db:
            self.log_warning("NtmProfiler output missing pipeline database versions")
            return None

        return SoupVersion(
            name=db.get("name"),
            version=get_db_version(db),
            type=SoupType.DB,
        )
