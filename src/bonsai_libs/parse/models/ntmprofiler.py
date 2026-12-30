"""NTM-Profiler specific data models."""

from typing import Any, TypeAlias

from pydantic import Field, TypeAdapter

from bonsai_libs.parse.core.registry import (
    register_result_element_models,
    register_result_model,
)

from .base import (
    BaseSpeciesPrediction,
    ElementTypeResult,
    GeneBase,
    PhenotypeModelMixin,
    RWModel,
    VariantBase,
)
from .enums import AnalysisSoftware, AnalysisType


class NtmProfilerSpeciesPrediction(BaseSpeciesPrediction):
    """Species called by NTM-Profiler."""

    ani: float | None = Field(None, description="Average nucleotide identity to the reference")
    abundance: float | None = None
    relative_abundance: float | None = None
    coverage: float | None = None
    accession: str | None = Field(None, description="Assembly the call was made against")
    prediction_method: str | None = None
    passed_qc: bool = Field(True, description="False for calls reported under qc_fail_taxa")
    notes: list[str] = Field(default_factory=list)


NtmProfilerSpeciesPredictions: TypeAlias = list[NtmProfilerSpeciesPrediction]
register_result_model(
    AnalysisSoftware.NTMPROFILER,
    AnalysisType.SPECIES,
)(TypeAdapter(NtmProfilerSpeciesPredictions))


class NtmProfilerBarcode(RWModel):
    """Sub-species barcode call made by NTM-Profiler."""

    id: str
    frequency: float | None = None
    info: list[dict[str, Any]] = Field(default_factory=list)
    support: list[dict[str, Any]] = Field(default_factory=list)


NtmProfilerBarcodes: TypeAlias = list[NtmProfilerBarcode]
register_result_model(
    AnalysisSoftware.NTMPROFILER,
    AnalysisType.LINEAGE,
)(TypeAdapter(NtmProfilerBarcodes))


class NtmProfilerVariant(VariantBase):
    """Container for NTM-Profiler variant information."""

    variant_effect: str | None = None
    hgvs_nt_change: str | None = Field(default=None, description="DNA change in HGVS format")
    hgvs_aa_change: str | None = Field(default=None, description="Protein change in HGVS format")


class NtmProfilerGene(GeneBase, PhenotypeModelMixin):
    """Resistance gene reported by NTM-Profiler."""

    gene_state: str | None = Field(
        None, description="Gene state reported by the tool, for example resistance_gene"
    )
    passed_qc: bool | None = Field(
        None, description="Describe if the gene has passed the tool qc check"
    )


@register_result_model(AnalysisSoftware.NTMPROFILER, AnalysisType.AMR)
class NtmProfilerAmrResult(ElementTypeResult):
    """AMR result reported by NTM-Profiler."""

    notes: list[str] = Field(default_factory=list, description="Rules applied to the prediction")


register_result_element_models(
    AnalysisSoftware.NTMPROFILER,
    AnalysisType.AMR,
    field_models={
        "genes": NtmProfilerGene,
        "variants": NtmProfilerVariant,
    },
)
