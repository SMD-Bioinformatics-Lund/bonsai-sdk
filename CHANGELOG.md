## [Unreleased]

### Added

- Pass on the TB-Profiler drug level interpretation (call, resistance level, mechanisms, comments and intrinsic resistance), the rules applied to the prediction and the resistance type. The fields are optional, so TB-Profiler v6 results parse as before. [#34](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/34)
- Parse NTM-Profiler results into species predictions, AMR and sub-species barcode calls. Both result types are handled: a species-only result reports its taxa and no resistance. Taxa failing QC are kept and flagged rather than dropped, resistance genes are parsed alongside variants, and the species-specific resistance database is reported as the database version, falling back to the species database. Susceptible drugs are not listed, since NTM-Profiler reports no drug panel. [#36](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/issues/36)

### Changed

### Fixed

- Parse TB-Profiler v7 output: use `drug_resistance_interpretation` for the S/R profile, leaving out drugs whose only findings carry a warning (`W`), pass on `resistance_level` and read the lowercase db `date`. Scale lineage fractions to 0-1 for TB-Profiler 6.6.4 and later, which write percentages. [#33](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/issues/33)

## [v0.5.0]

### Added

- Serialize a computed STX `gene_symbol` display field containing distinct `stx1` and `stx2` types in hit order, stripping subtype suffixes and deduplicating hits across databases. Regenerate it from `hits` when loading results, retaining every supporting hit and its original details. [#27](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/27)
- Parse Kraken reports into species predictions in the Bracken format, keeping only species-level rows with reads.

### Changed

### Fixed

- Preserve missing Gambitcore QC flags, core metrics and scientific names when an assessment is skipped. Report malformed core counts with their input value. [#32](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/32)
- Preserve ResFinder gene and variant database identifiers in parsed and serialized results so Bonsai can populate both AMR table database captions. Accept database references stored as strings or lists. [#31](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/31)
- Parse Mykrobe species-only and lineage-only selections without relying on the AMR parsing branch to initialize the analysis type. [#30](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/30)
- Return an empty species list for header-only Bracken reports instead of a nested result dictionary. [#30](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/30)
- Report samtools paired reads as read pairs rather than individual reads. [#30](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/30)
- Include STX genes from the general virulence database alongside all dedicated `stx` database hits for VirulenceFinder v2/v3. Preserve hit origins in `ref_database`, using v2 database keys and v3 JSON reference attributes. [#20](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/20)
- Return every VirulenceFinder v2/v3 STX match in a `hits` collection instead of a single best-hit result. Load stored multi-hit results into the STX result model. [#20](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/20)
- Assign unique Mykrobe variant IDs across all drug rows in each parsed AMR result so ID-based curation, position lookup, and exports can distinguish findings. [#21](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/21)
- Assign unique Mykrobe variant IDs across all drug rows in each parsed AMR result so ID-based curation, position lookup, and exports can distinguish findings. Existing stored results and curations are not migrated. [#21](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/21)
- Report unreadable or invalid ResFinder and MLST JSON as parser errors instead of absent results or "No findings"; validate MLST result counts. [#25](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/25)
- Preserve parser exceptions as error envelopes in the shared wrapper instead of falling through with an uninitialized result. [#25](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/25)
- Rewind multipart file streams to the beginning before retrying uploads after timeouts or connection failures, preserving analysis, coverage, and signature content. Fail explicitly if a stream cannot be rewound instead of retrying with empty files. Retries resend whole files, including caller-provided streams. [#24](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/24)
- Preserve ResFinder gene antibiotic annotations in parsed and serialized results; previously the gene model silently discarded them. [#18](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/18)

### Migration

- Reparse and reimport original ResFinder JSON results to populate database references in existing stored analyses. Upgrading alone does not update stored records; rerunning ResFinder is unnecessary. [#31](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/31)
- Reparse and reimport original samtools reports to correct read-pair counts in existing stored QC results; upgrading alone does not update stored values. [#30](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/30)
- Existing multi-hit STX records can be loaded and serialized with the new display field without reparsing their original reports. Re-import existing analyses to persist the field for database summary queries; upgrading alone does not modify stored records. [#27](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/27)
- Reparse and reimport existing VirulenceFinder JSON results to populate each STX hit's `ref_database`, include previously omitted general-database STX hits, and convert older single-gene results to the `hits` format. Upgrading alone does not update stored results. The original JSON files can be reused without rerunning VirulenceFinder. [#20](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/20)
- To correct IDs in existing Mykrobe AMR results, reparse and reimport the original Mykrobe CSV files with the updated parser. Upgrading alone does not renumber stored results; rerunning Mykrobe or reloading other analyses is unnecessary. Existing curations are not migrated. Where manual annotations exist, reconcile them against the actual variants before replacing results, since old numeric IDs may identify multiple findings. [#21](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/21)

## [v0.4.0]

### Changed

- `CreateGroupInput` requires a `group_key`, the stable name Bonsai uploads use to reference a group. Callers that created groups without one need to supply it.
- `contig_id` is mandatory on gene hits, so results without it no longer validate.

### Fixed

- Send a sample's groups when creating it; they were dropped.
- Carry a group's `group_key` on group responses.
- Lower the scipy floor to 1.14 so older Linux systems can install a prebuilt wheel with `pip install --prefer-binary`.
- Declare `email-validator`, which the API client models need.
- Replace the stale sample configs in `tests/fixtures` with manifests in the current `jasentool create-yaml` format, and test that they point to existing files.
- Return LIMS export bytes from the underlying HTTP response instead of accessing a nonexistent attribute on ApiResponse. [#12](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/12)
- Keep AMRFinder AMR and stress genes in their correct result categories and exclude AMR point variants from stress results. [#11](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/11)
- Preserve AMRFinder contig coordinates, alignment lengths, and closest-reference names when parsing gene hits. [#11](https://github.com/SMD-Bioinformatics-Lund/bonsai-sdk/pull/11)

## [v0.3.0]

### Added

- Added reusable analysis parsers migrated from Bonsai PRP, including support for current and legacy result formats.
- Added API client support for reference genomes, annotation tracks, external sample IDs, analysis subcommands, and server-generated group IDs.
- Added post-alignment QC parsing from samtools coverage and legacy output files.

## [v0.2.1]

### Fixed

- Fixed sample and analysis-result upload response handling.

## [v0.2.0]

### Added

- Added API client methods for creating and retrieving users and groups.
- Added shared request helpers and response models.

### Changed

- Improved API error handling and JSON serialization of sample models.

## [v0.1.0]

### Added

- Initial release of the Bonsai SDK API client.
