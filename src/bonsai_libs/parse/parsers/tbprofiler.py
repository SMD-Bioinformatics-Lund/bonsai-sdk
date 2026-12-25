"""Parse TBprofiler result."""

from typing import Any, Sequence

from packaging.version import Version

from bonsai_libs.parse.io.json import read_json
from bonsai_libs.parse.io.types import StreamOrPath
from bonsai_libs.parse.core.base import BaseParser
from bonsai_libs.parse.models.base import ParseImplOut
from bonsai_libs.parse.core.envelope import run_as_envelope
from bonsai_libs.parse.core.registry import register_parser
from bonsai_libs.parse.exceptions import AbsentResultError
from bonsai_libs.parse.models.base import PhenotypeInfo, SoupVersion
from bonsai_libs.parse.models.enums import (
    AnalysisSoftware,
    AnalysisType,
    AnnotationType,
    ElementType,
    SoupType,
    VariantSubType,
    VariantType,
)
from bonsai_libs.parse.models.phenotype import (
    TbProfilerAmrResult,
    TbProfilerDrugInterpretation,
    TbProfilerVariant,
)
from bonsai_libs.parse.models.typing import LineageInformation, LineageResults

from .utils import get_db_version

TBPROFILER = AnalysisSoftware.TBPROFILER
WARNING_ONLY = "W"
INTRINSIC_MECHANISM = "intrinsic_resistance"
PERCENT_LINEAGES_SINCE = Version("6.6.4")


def _get_sr_profie(pred: dict[str, Any]) -> dict[str, list[str]]:
    """Get tbprofiler susceptibility/resistance profile."""
    drugs = [
        "ofloxacin",
        "moxifloxacin",
        "isoniazid",
        "delamanid",
        "kanamycin",
        "amikacin",
        "ethambutol",
        "ethionamide",
        "streptomycin",
        "ciprofloxacin",
        "levofloxacin",
        "pyrazinamide",
        "linezolid",
        "rifampicin",
        "capreomycin",
    ]

    interpretation = pred.get("drug_resistance_interpretation")
    resistant: set[str] = set()
    if interpretation:
        called = [entry for entry in interpretation if entry["interpretation"] != WARNING_ONLY]
        drugs = [entry["drug"] for entry in called]
        resistant = {entry["drug"] for entry in called if entry["interpretation"]}
    else:
        for hit in pred.get("dr_variants", []) or []:
            for drug in hit.get("gene_associated_drugs", []) or []:
                resistant.add(drug)

    susceptible = [drug for drug in drugs if drug not in resistant]
    return {"susceptible": sorted(susceptible), "resistant": sorted(resistant)}


def _parse_variants(pred: dict[str, Any]) -> Sequence[TbProfilerVariant]:
    """Get resistance genes from tbprofiler result."""
    # Find variant caller if present
    variant_caller = None
    for prog in pred.get("pipeline", {}).get("software", []) or []:
        if (prog.get("process") or "").lower() == "variant_calling":
            variant_caller = prog.get("software")
            break

    # tbprofiler report three categories of variants
    # - dr_variants: known resistance variants
    # - qc_fail_variants: known resistance variants failing qc
    # - other_variants: variants not in the database but in genes
    #                   associated with resistance
    results: list[TbProfilerVariant] = []
    var_id = 1
    for result_type in ("dr_variants", "other_variants", "qc_fail_variants"):
        # associated with passed/ failed qc
        passed_qc = result_type != "qc_fail_variants"

        # parse variants
        for hit in pred.get(result_type, []) or []:
            ref_nt = hit.get("ref") or ""
            alt_nt = hit.get("alt") or ""
            is_sv = bool(hit.get("sv"))

            # Determine type based on length change and/ or SV flag
            var_len = abs(len(ref_nt) - len(alt_nt))
            if is_sv or var_len >= 50:
                var_type = VariantType.SV
            elif 1 < var_len < 50:
                var_type = VariantType.INDEL
            else:
                var_type = VariantType.SNV

            # Determine subtype
            if len(ref_nt) == len(alt_nt):
                var_sub_type = VariantSubType.SUBSTITUTION
            elif len(ref_nt) > len(alt_nt):
                var_sub_type = VariantSubType.DELETION
            else:
                var_sub_type = VariantSubType.INSERTION

            results.append(
                TbProfilerVariant(
                    # classificatoin
                    id=var_id,
                    variant_type=var_type,
                    variant_subtype=var_sub_type,
                    phenotypes=parse_drug_resistance_info(hit.get("annotation", [])),
                    # location
                    reference_sequence=hit["gene_name"],
                    accession=hit["feature_id"],
                    start=int(hit["pos"]),
                    end=int(hit["pos"]) + len(alt_nt),
                    ref_nt=ref_nt,
                    alt_nt=alt_nt,
                    # consequense
                    variant_effect=hit["type"],
                    hgvs_nt_change=hit["nucleotide_change"],
                    hgvs_aa_change=hit["protein_change"],
                    # prediction info
                    depth=hit["depth"],
                    frequency=float(hit["freq"]),
                    method=variant_caller,
                    passed_qc=passed_qc,
                )
            )
            var_id += 1  # increment variant id
    # sort variants
    if len(results) == 0:
        raise AbsentResultError("No resistance variants in results.")

    return sorted(results, key=lambda v: (v.reference_sequence, v.start))


def parse_drug_resistance_info(drugs: list[dict[str, str]]) -> list[PhenotypeInfo]:
    """Parse drug info into the standard format.

    :param drugs: TbProfiler drug info
    :type drugs: list[dict[str, str]]
    :return: Formatted phenotype info
    :rtype: list[PhenotypeInfo]
    """
    phenotypes: list[PhenotypeInfo] = []
    for drug in drugs:
        reference = drug.get("comment")
        phenotypes.append(
            PhenotypeInfo(
                name=drug["drug"],
                type=ElementType.AMR,
                resistance_level=(drug.get("resistance_level") or "").lower() or None,
                reference=[] if reference is None else [reference],
                annotation_type=AnnotationType.TOOL,
                annotation_author=AnalysisSoftware.TBPROFILER.value,
                note=drug.get("confidence"),
                source=drug.get("source"),
            )
        )
    return phenotypes


def _parse_drug_interpretations(
    pred: dict[str, Any],
) -> list[TbProfilerDrugInterpretation]:
    """Get the drug level calls from a tbprofiler result.

    Returns an empty list for versions that report no drug interpretation.
    """
    interpretations: list[TbProfilerDrugInterpretation] = []
    for entry in pred.get("drug_resistance_interpretation") or []:
        call = (entry.get("interpretation") or "").strip()
        if not call:
            continue
        mechanisms = [str(mech) for mech in entry.get("resistance_mechanisms") or [] if mech]
        levels = [str(level).lower() for level in entry.get("resistance_level") or [] if level]
        interpretations.append(
            TbProfilerDrugInterpretation(
                drug=entry["drug"],
                interpretation=call,
                resistance_level=levels[0] if levels else None,
                mechanisms=mechanisms,
                comments=[str(comment) for comment in entry.get("comments") or [] if comment],
                intrinsic=INTRINSIC_MECHANISM in mechanisms,
            )
        )
    return interpretations


def _to_lineage_result(pred: dict[str, Any]) -> LineageResults:
    """Transpose prediction result into a lineage object."""

    software_version = Version((pred.get("pipeline") or {}).get("software_version") or "0")
    fraction_scale = 100 if software_version >= PERCENT_LINEAGES_SINCE else 1

    return [
        LineageInformation(
            lineage=lin["lineage"],
            family=lin["family"],
            rd=lin["rd"],
            fraction=lin["fraction"] / fraction_scale,
            support=lin["support"],
        )
        for lin in (pred.get("lineage") or [])
    ]


def _to_amr_result(pred: dict[str, Any]) -> TbProfilerAmrResult:
    return TbProfilerAmrResult(
        phenotypes=_get_sr_profie(pred),
        genes=[],
        variants=_parse_variants(pred),
        drug_interpretations=_parse_drug_interpretations(pred),
        notes=[str(note) for note in pred.get("notes") or [] if note],
        resistance_type=pred.get("drtype") or None,
    )


@register_parser(TBPROFILER)
class TbProfilerParser(BaseParser):
    """TbProfiler parser."""

    software = TBPROFILER
    parser_name = "TbProfilerParser"
    parser_version = 2
    schema_version = 1

    produces = {AnalysisType.AMR, AnalysisType.LINEAGE}

    def _parse_impl(
        self, source: StreamOrPath, *, want: set[AnalysisType], **kwargs: Any
    ) -> ParseImplOut:
        """Perform the bulk parsing."""

        data = read_json(source)

        out: dict[AnalysisType, Any] = {}

        base_meta = {"parser": self.parser_name, "software": self.software}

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
            self.log_info("Parsing AMR results")
            out[AnalysisType.LINEAGE] = run_as_envelope(
                analysis_name=AnalysisType.AMR,
                fn=lambda: _to_lineage_result(data),
                reason_if_absent="No lineage identification identified.",
                reason_if_empty="No findings",
                meta=base_meta,
                logger=self.logger,
            )

        return out

    def get_version(self, source: StreamOrPath) -> SoupVersion | None:
        """
        Optional helper: extract db version info (if present).
        Not part of BaseParser, but consistent with your pattern elsewhere.
        """
        pred = read_json(source)
        db = pred.get("pipeline", {}).get("db_version")

        if not db:
            self.log_warning("TbProfiler output missing pipeline.db_version")
            return None

        return SoupVersion(
            name=db.get("name"),
            version=get_db_version(db),
            type=SoupType.DB,
        )
