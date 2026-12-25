"""AMRfinder specific models."""

from pydantic import Field

from bonsai_libs.parse.models.enums import AnalysisSoftware, AnalysisType
from bonsai_libs.parse.core.registry import (
    register_result_element_models,
    register_result_model,
)

from .base import (
    DatabaseReferenceMixin,
    ElementTypeResult,
    GeneBase,
    PhenotypeModelMixin,
    RWModel,
    VariantBase,
)
from .enums import SequenceStrand


class AmrFinderGene(GeneBase):
    """Container for AMRFinder gene prediction information."""

    contig_id: str
    query_start_pos: int | None = Field(None, description="Start position on the assembly")
    query_end_pos: int | None = Field(None, description="End position on the assembly")
    strand: SequenceStrand | None = None
    alignment_length: int | None = Field(None, description="Length of the sequence alignment")
    close_seq_name: str | None = Field(None, description="Name of the closest reference sequence")


class ResfinderGene(GeneBase, PhenotypeModelMixin, DatabaseReferenceMixin):
    """ResFinder gene hit with antibiotic annotations and its source database."""


class ResfinderVariant(VariantBase, DatabaseReferenceMixin):
    """ResFinder variant with its source database."""


class AmrFinderResistanceGene(AmrFinderGene, PhenotypeModelMixin):
    """For resistance predictions."""


class AmrFinderVirulenceGene(AmrFinderGene, DatabaseReferenceMixin):
    """Container for virulence gene information"""


class AmrFinderVariant(VariantBase):
    """Container for AmrFinder variant information."""

    contig_id: str
    query_start_pos: int = Field(..., description="Alignment start in contig")
    query_end_pos: int = Field(..., description="Alignment start in contig")
    ref_gene_length: int | None = Field(
        None,
        alias="target_length",
        description="The length of the reference protein or gene.",
    )
    strand: SequenceStrand | None = None
    coverage: float
    identity: float


class TbProfilerVariant(VariantBase):
    """Container for TbProfiler variant information"""

    variant_effect: str | None = None
    hgvs_nt_change: str | None = Field(default=None, description="DNA change in HGVS format")
    hgvs_aa_change: str | None = Field(default=None, description="Protein change in HGVS format")


class TbProfilerDrugInterpretation(RWModel):
    """Drug level resistance call made by TbProfiler."""

    drug: str
    interpretation: str = Field(..., description="Drug level call, for example R, R (high) or W")
    resistance_level: str | None = Field(None, description="Expected resistance level")
    mechanisms: list[str] = Field(
        default_factory=list, description="Variants or rules the call was based on"
    )
    comments: list[str] = Field(
        default_factory=list, description="Catalogue comments supporting the call"
    )
    intrinsic: bool = Field(False, description="Whether the species is intrinsically resistant")


@register_result_model(AnalysisSoftware.TBPROFILER, AnalysisType.AMR)
class TbProfilerAmrResult(ElementTypeResult):
    """AMR result with the drug level interpretation made by TbProfiler."""

    drug_interpretations: list[TbProfilerDrugInterpretation] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list, description="Rules applied to the prediction")
    resistance_type: str | None = Field(None, description="Resistance type, for example Pre-XDR-TB")


# ---------------------------------------------------------------------------
# Register phenotype models

register_result_element_models(
    AnalysisSoftware.AMRFINDER,
    AnalysisType.AMR,
    field_models={
        "genes": AmrFinderResistanceGene,
        "variants": AmrFinderVariant,
    },
)

register_result_element_models(
    AnalysisSoftware.AMRFINDER,
    AnalysisType.VIRULENCE,
    field_models={"genes": AmrFinderVirulenceGene},
)

register_result_element_models(
    AnalysisSoftware.AMRFINDER,
    AnalysisType.STRESS,
    field_models={"genes": AmrFinderGene},
)

register_result_element_models(
    AnalysisSoftware.TBPROFILER,
    AnalysisType.AMR,
    field_models={"variants": TbProfilerVariant},
)
